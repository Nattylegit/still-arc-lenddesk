from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import asyncio  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
from contextlib import suppress  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from pymongo import ASCENDING, DESCENDING, IndexModel  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from db import db, client  # noqa: E402
from auth import router as auth_router, seed_admin  # noqa: E402
from crm import router as crm_router, ENTITY_NAMES  # noqa: E402
from research import router as research_router  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def _ix(*fields, unique=False):
    return IndexModel([(f, ASCENDING) for f in fields], name="_".join(fields), unique=unique)


INDEXES: dict[str, list[IndexModel]] = {
    "users": [_ix("email", unique=True)],
    "login_attempts": [_ix("identifier")],
    "activities": [_ix("id", unique=True), _ix("entity_type", "entity_id"),
                   IndexModel([("occurred_at", DESCENDING)], name="occurred_desc")],
    "tasks": [_ix("id", unique=True), _ix("status"), _ix("due_date"), _ix("entity_id")],
    "research_logs": [_ix("id", unique=True), IndexModel([("fetched_at", DESCENDING)], name="fetched_desc")],
}
for _name in ENTITY_NAMES:
    INDEXES[_name] = [
        _ix("id", unique=True), IndexModel([("updated_at", DESCENDING)], name="updated_desc"),
        _ix("next_action_due"), _ix("dedupe.name"), _ix("dedupe.email"), _ix("dedupe.phone"), _ix("dedupe.domain"),
    ]
INDEXES["companies"] += [_ix("referral_partner_id"), _ix("segment")]
INDEXES["contacts"] += [_ix("company_id"), _ix("partner_id")]
INDEXES["opportunities"] += [_ix("company_id"), _ix("referral_partner_id"), _ix("contact_id"), _ix("stage")]


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)


app = FastAPI(title="LendDesk API")
app.include_router(auth_router)
app.include_router(research_router)
app.include_router(crm_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:8765,http://127.0.0.1:8765").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.on_event("startup")
async def startup():
    await seed_admin()
    app.state.index_task = asyncio.create_task(ensure_indexes())


@app.on_event("shutdown")
async def shutdown():
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()


# Same-origin local client; API routes are registered above this mount.
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory=ROOT_DIR.parent / "web", html=True), name="web")
