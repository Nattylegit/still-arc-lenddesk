import csv
import io
import json
import re
from datetime import date, timedelta
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import ValidationError

from auth import current_user
from db import PROJ, db, new_id, now_iso, utc_today
from models import (META, CLOSED_STAGES, ActivityIn, CommissionIn, CompanyIn, CompleteIn, ContactIn, MergeIn,
                    NoteIn, OpportunityIn, PartnerIn, StageIn, TaskIn, values)

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])

ENTITY_NAMES = ["partners", "companies", "contacts", "opportunities"]
MODELS = {"partners": PartnerIn, "companies": CompanyIn, "contacts": ContactIn, "opportunities": OpportunityIn}
SEARCH = {
    "partners": ["name", "organization", "email", "phone", "city", "notes"],
    "companies": ["name", "industry", "email", "phone", "city", "website", "notes"],
    "contacts": ["first_name", "last_name", "email", "phone", "title"],
    "opportunities": ["title", "funding_purpose", "lender_name", "notes"],
}
FILTERS = {
    "partners": ["category", "relationship_status"],
    "companies": ["segment", "relationship_status", "referral_partner_id"],
    "contacts": ["company_id", "partner_id"],
    "opportunities": ["stage", "segment", "company_id", "referral_partner_id", "product_type", "commission_status"],
}
REFS = {
    "partners": {},
    "companies": {"referral_partner_id": "partners"},
    "contacts": {"company_id": "companies", "partner_id": "partners"},
    "opportunities": {"company_id": "companies", "contact_id": "contacts", "referral_partner_id": "partners"},
}
MERGEABLE = {"partners", "companies", "contacts"}
NAME_SUFFIX = re.compile(r"\b(llc|inc|incorporated|co|corp|corporation|ltd|company|pllc|pc|lp|llp|the)\b")


def label(key, value):
    return next((o["label"] for o in META[key] if o["value"] == value), value)


def display_name(entity: str, d: dict) -> str:
    if entity == "contacts":
        return " ".join(filter(None, [d.get("first_name"), d.get("last_name")])) or "Unnamed contact"
    if entity == "opportunities":
        return d.get("title") or "Funding opportunity"
    if entity == "tasks":
        return d.get("title")
    return d.get("name") or "Unnamed"


def _validation_detail(e: ValidationError):
    out = []
    for err in e.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        msg = err.get("msg", "Invalid value").replace("Value error, ", "")
        out.append({"msg": f"{loc}: {msg}" if loc else msg})
    return out


def validate(model, body) -> dict:
    try:
        return model.model_validate(body).model_dump(mode="json")
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=_validation_detail(e))


async def get_or_404(coll: str, item_id: str) -> dict:
    doc = await db[coll].find_one({"id": item_id}, PROJ)
    if not doc:
        raise HTTPException(status_code=404, detail="Record not found")
    return {k: v for k, v in doc.items() if k != "_id"}


# ---------- dedupe ----------
def norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = NAME_SUFFIX.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip() or None


def domain_of(url):
    if not url:
        return None
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else (host or None)


def phone_digits(p):
    d = re.sub(r"\D", "", p or "")
    return d[-10:] if len(d) >= 7 else None


def dedupe_keys(entity: str, d: dict) -> dict:
    keys = {"email": (d.get("email") or "").lower() or None, "phone": phone_digits(d.get("phone"))}
    if entity in ("partners", "companies"):
        keys["name"] = norm_name(d.get("name"))
        keys["domain"] = domain_of(d.get("website"))
    elif entity == "contacts":
        keys["name"] = norm_name(f"{d.get('first_name') or ''} {d.get('last_name') or ''}")
    else:
        keys = {}
    return keys


async def find_duplicates(entity: str, keys: dict, data: dict, exclude_id: Optional[str] = None) -> list:
    ors = [{f"dedupe.{k}": keys[k]} for k in ("email", "phone", "domain") if keys.get(k)]
    if keys.get("name"):
        q = {"dedupe.name": keys["name"]}
        if entity == "contacts":
            q["company_id"] = data.get("company_id")
        ors.append(q)
    if not ors:
        return []
    query = {"$or": ors}
    if exclude_id:
        query["id"] = {"$ne": exclude_id}
    docs = await db[entity].find(query, {"_id": 0}).limit(10).to_list(10)
    labels = {"name": "same name", "email": "same email", "phone": "same phone", "domain": "same website"}
    return [{
        "id": d["id"], "name": display_name(entity, d),
        "reasons": [labels[k] for k in labels if keys.get(k) and d.get("dedupe", {}).get(k) == keys[k]],
    } for d in docs]


# ---------- helpers ----------
async def check_refs(entity: str, data: dict):
    for f, coll in REFS[entity].items():
        if data.get(f) and not await db[coll].find_one({"id": data[f]}, {"_id": 1}):
            raise HTTPException(status_code=422, detail=f"{f}: linked record not found")


async def attach_names(entity: str, items: list):
    for f, coll in REFS[entity].items():
        ids = list({i[f] for i in items if i.get(f)})
        names = {}
        if ids:
            docs = await db[coll].find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "name": 1, "first_name": 1,
                                                              "last_name": 1}).to_list(None)
            names = {d["id"]: display_name(coll, d) for d in docs}
        for i in items:
            i[f.replace("_id", "_name")] = names.get(i.get(f))
    return items


async def prep_opportunity(data: dict):
    company = await db.companies.find_one({"id": data["company_id"]}, {"_id": 0})
    data["segment"] = company.get("segment")
    if not data.get("referral_partner_id"):
        data["referral_partner_id"] = company.get("referral_partner_id")
    if not data.get("title"):
        kind = label("product_types", data["product_type"]) if data.get("product_type") else "Funding"
        data["title"] = f"{company['name']} – {kind}"


def status_update(user, frm, to, note):
    return {"id": new_id(), "at": now_iso(), "from": frm, "to": to, "note": note, "by": user["email"]}


async def parse_body(request: Request):
    try:
        return await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")


# ---------- generic CRUD ----------
def make_list(entity):
    async def list_items(request: Request, q: Optional[str] = None, overdue: bool = False,
                         today: Optional[str] = None, limit: int = Query(500, ge=1, le=5000)):
        query = {f: request.query_params[f] for f in FILTERS[entity] if request.query_params.get(f)}
        if q:
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            query["$or"] = [{f: rx} for f in SEARCH[entity]]
        if overdue:
            query["next_action_due"] = {"$lt": today or utc_today(), "$ne": None}
        items = await db[entity].find(query, PROJ).sort("updated_at", -1).limit(limit).to_list(limit)
        return await attach_names(entity, items)
    return list_items


def make_get(entity):
    async def get_item(item_id: str):
        doc = await get_or_404(entity, item_id)
        await attach_names(entity, [doc])
        doc["linked"] = await linked_for(entity, doc)
        return doc
    return get_item


async def _find(coll, query):
    items = await db[coll].find(query, PROJ).sort("updated_at", -1).to_list(500)
    return await attach_names(coll, items)


async def _one(coll, item_id):
    return await db[coll].find_one({"id": item_id}, PROJ) if item_id else None


async def linked_for(entity, doc):
    i = doc["id"]
    if entity == "partners":
        return {"companies": await _find("companies", {"referral_partner_id": i}),
                "contacts": await _find("contacts", {"partner_id": i}),
                "opportunities": await _find("opportunities", {"referral_partner_id": i})}
    if entity == "companies":
        return {"partner": await _one("partners", doc.get("referral_partner_id")),
                "contacts": await _find("contacts", {"company_id": i}),
                "opportunities": await _find("opportunities", {"company_id": i})}
    if entity == "contacts":
        return {"company": await _one("companies", doc.get("company_id")),
                "partner": await _one("partners", doc.get("partner_id")),
                "opportunities": await _find("opportunities", {"contact_id": i})}
    return {"company": await _one("companies", doc.get("company_id")),
            "contact": await _one("contacts", doc.get("contact_id")),
            "partner": await _one("partners", doc.get("referral_partner_id"))}


def make_create(entity):
    async def create_item(request: Request, force: bool = False, user: dict = Depends(current_user)):
        data = validate(MODELS[entity], await parse_body(request))
        await check_refs(entity, data)
        if entity == "opportunities":
            if data.get("stage") == "funded":
                raise HTTPException(status_code=400, detail="New opportunities cannot start as Funded. "
                                                            "Create it, then mark it funded with confirmation.")
            await prep_opportunity(data)
        keys = dedupe_keys(entity, data)
        if not force:
            dups = await find_duplicates(entity, keys, data)
            if dups:
                raise HTTPException(status_code=409, detail={"message": "Possible duplicate found",
                                                             "duplicates": dups})
        now = now_iso()
        doc = {"id": new_id(), **data, "dedupe": keys, "created_at": now, "updated_at": now,
               "last_contacted_at": None}
        if entity == "opportunities":
            doc.update(commission_status="expected" if data.get("expected_commission") else "none",
                       received_commission=None, received_date=None, funded_amount=None, funded_date=None,
                       funded_confirmed_at=None, commission_paid_confirmed_at=None,
                       status_updates=[status_update(user, None, data["stage"], "Opportunity created")])
        await db[entity].insert_one(doc)
        return await get_or_404(entity, doc["id"])
    return create_item


def make_update(entity):
    async def update_item(item_id: str, request: Request, force: bool = False):
        await get_or_404(entity, item_id)
        data = validate(MODELS[entity], await parse_body(request))
        await check_refs(entity, data)
        if entity == "opportunities":
            data.pop("stage", None)
            await prep_opportunity(data)
        keys = dedupe_keys(entity, data)
        if not force:
            dups = await find_duplicates(entity, keys, data, exclude_id=item_id)
            if dups:
                raise HTTPException(status_code=409, detail={"message": "Possible duplicate found",
                                                             "duplicates": dups})
        await db[entity].update_one({"id": item_id}, {"$set": {**data, "dedupe": keys, "updated_at": now_iso()}})
        if entity == "companies":
            await db.opportunities.update_many({"company_id": item_id}, {"$set": {"segment": data["segment"]}})
        return await get_or_404(entity, item_id)
    return update_item


def make_delete(entity):
    async def delete_item(item_id: str):
        await get_or_404(entity, item_id)
        if entity == "companies":
            n = await db.opportunities.count_documents({"company_id": item_id})
            if n:
                raise HTTPException(status_code=409, detail=f"This business has {n} funding opportunit"
                                                            f"{'y' if n == 1 else 'ies'}. Delete those first.")
            await db.contacts.update_many({"company_id": item_id}, {"$set": {"company_id": None}})
        elif entity == "partners":
            await db.companies.update_many({"referral_partner_id": item_id}, {"$set": {"referral_partner_id": None}})
            await db.contacts.update_many({"partner_id": item_id}, {"$set": {"partner_id": None}})
            await db.opportunities.update_many({"referral_partner_id": item_id},
                                               {"$set": {"referral_partner_id": None}})
        elif entity == "contacts":
            await db.opportunities.update_many({"contact_id": item_id}, {"$set": {"contact_id": None}})
        await db.activities.delete_many({"entity_type": entity, "entity_id": item_id})
        await db.tasks.update_many({"entity_id": item_id}, {"$set": {"entity_type": None, "entity_id": None}})
        await db[entity].delete_one({"id": item_id})
        return {"ok": True}
    return delete_item


RELINK = {
    "partners": [("companies", "referral_partner_id"), ("contacts", "partner_id"),
                 ("opportunities", "referral_partner_id")],
    "companies": [("contacts", "company_id"), ("opportunities", "company_id")],
    "contacts": [("opportunities", "contact_id")],
}


def make_merge(entity):
    async def merge_item(item_id: str, body: MergeIn, user: dict = Depends(current_user)):
        if body.source_id == item_id:
            raise HTTPException(status_code=400, detail="Cannot merge a record into itself")
        target = await db[entity].find_one({"id": item_id}, {"_id": 0})
        source = await db[entity].find_one({"id": body.source_id}, {"_id": 0})
        if not target or not source:
            raise HTTPException(status_code=404, detail="Record not found")
        skip = {"id", "created_at", "updated_at", "dedupe", "notes", "source_urls", "tags"}
        update = {k: v for k, v in source.items() if k not in skip and v not in (None, "", []) and
                  target.get(k) in (None, "", [])}
        if source.get("notes"):
            update["notes"] = "\n\n".join(filter(None, [
                target.get("notes"), f"--- Merged from {display_name(entity, source)} ---\n{source['notes']}"]))
        for f in ("source_urls", "tags"):
            update[f] = list(dict.fromkeys((target.get(f) or []) + (source.get(f) or [])))
        merged = {**target, **update}
        update["dedupe"] = dedupe_keys(entity, merged)
        update["updated_at"] = now_iso()
        await db[entity].update_one({"id": item_id}, {"$set": update})
        for coll, field in RELINK[entity]:
            await db[coll].update_many({field: body.source_id}, {"$set": {field: item_id}})
        if entity == "companies":
            await db.opportunities.update_many({"company_id": item_id}, {"$set": {"segment": merged.get("segment")}})
        await db.activities.update_many({"entity_type": entity, "entity_id": body.source_id},
                                        {"$set": {"entity_id": item_id}})
        await db.tasks.update_many({"entity_id": body.source_id}, {"$set": {"entity_id": item_id}})
        await db[entity].delete_one({"id": body.source_id})
        await db.activities.insert_one({
            "id": new_id(), "entity_type": entity, "entity_id": item_id, "kind": "note",
            "summary": f"Merged duplicate record '{display_name(entity, source)}' into this record.",
            "occurred_at": utc_today(), "created_at": now_iso(), "by": user["email"]})
        return await get_or_404(entity, item_id)
    return merge_item


# ---------- static routes (declared before generic ones) ----------
@router.get("/meta")
async def meta():
    return META


@router.get("/search")
async def global_search(q: str = Query(..., min_length=1, max_length=100)):
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    out = []
    for entity in ENTITY_NAMES:
        docs = await db[entity].find({"$or": [{f: rx} for f in SEARCH[entity]]}, PROJ).limit(6).to_list(6)
        out += [{"entity": entity, "id": d["id"], "name": display_name(entity, d)} for d in docs]
    return out


@router.post("/opportunities/{item_id}/stage")
async def change_stage(item_id: str, body: StageIn, user: dict = Depends(current_user)):
    opp = await get_or_404("opportunities", item_id)
    if body.stage not in values("deal_stages"):
        raise HTTPException(status_code=422, detail="Invalid stage")
    if body.stage == opp.get("stage"):
        return opp
    if body.stage == "funded" and not body.confirm:
        raise HTTPException(status_code=400, detail="Marking a deal Funded requires your explicit confirmation.")
    if opp.get("stage") == "funded" and opp.get("commission_status") == "paid":
        raise HTTPException(status_code=409, detail="Commission is already marked paid. Change the commission "
                                                    "status before moving this deal out of Funded.")
    update = {"stage": body.stage, "updated_at": now_iso()}
    if body.stage == "funded":
        update.update(funded_amount=body.funded_amount if body.funded_amount is not None
                      else opp.get("requested_amount"),
                      funded_date=(body.funded_date or date.today()).isoformat(),
                      funded_confirmed_at=now_iso(), funded_confirmed_by=user["email"])
    elif opp.get("stage") == "funded":
        update.update(funded_amount=None, funded_date=None, funded_confirmed_at=None, funded_confirmed_by=None)
    su = status_update(user, opp.get("stage"), body.stage, body.note)
    await db.opportunities.update_one({"id": item_id}, {"$set": update, "$push": {"status_updates": su}})
    return await get_or_404("opportunities", item_id)


@router.post("/opportunities/{item_id}/updates")
async def add_status_note(item_id: str, body: NoteIn, user: dict = Depends(current_user)):
    opp = await get_or_404("opportunities", item_id)
    su = status_update(user, opp.get("stage"), opp.get("stage"), body.note)
    await db.opportunities.update_one({"id": item_id}, {"$push": {"status_updates": su},
                                                         "$set": {"updated_at": now_iso()}})
    return await get_or_404("opportunities", item_id)


@router.post("/opportunities/{item_id}/commission")
async def update_commission(item_id: str, body: CommissionIn, user: dict = Depends(current_user)):
    opp = await get_or_404("opportunities", item_id)
    if body.commission_status not in values("commission_statuses"):
        raise HTTPException(status_code=422, detail="Invalid commission status")
    update = {"commission_status": body.commission_status, "updated_at": now_iso()}
    if body.expected_commission is not None:
        update["expected_commission"] = body.expected_commission
    if body.commission_status == "paid":
        if not body.confirm:
            raise HTTPException(status_code=400, detail="Marking a commission Paid requires your explicit "
                                                        "confirmation.")
        if opp.get("stage") != "funded":
            raise HTTPException(status_code=400, detail="A commission can only be marked paid on a Funded deal.")
        if body.received_commission is None:
            raise HTTPException(status_code=422, detail="Enter the commission amount you received.")
        update.update(received_commission=body.received_commission,
                      received_date=(body.received_date or date.today()).isoformat(),
                      commission_paid_confirmed_at=now_iso(), commission_paid_confirmed_by=user["email"])
    else:
        update.update(received_commission=None, received_date=None, commission_paid_confirmed_at=None,
                      commission_paid_confirmed_by=None)
    note = f"Commission marked {label('commission_statuses', body.commission_status)}"
    if body.note:
        note += f" – {body.note}"
    su = status_update(user, opp.get("stage"), opp.get("stage"), note)
    await db.opportunities.update_one({"id": item_id}, {"$set": update, "$push": {"status_updates": su}})
    return await get_or_404("opportunities", item_id)


# ---------- activities ----------
ACTIVITY_TYPES = set(ENTITY_NAMES)


@router.get("/activities")
async def list_activities(entity_type: Optional[str] = None, entity_id: Optional[str] = None,
                          limit: int = Query(200, ge=1, le=2000)):
    query = {k: v for k, v in {"entity_type": entity_type, "entity_id": entity_id}.items() if v}
    return await db.activities.find(query, {"_id": 0}).sort([("occurred_at", -1), ("created_at", -1)]) \
        .limit(limit).to_list(limit)


@router.post("/activities")
async def create_activity(request: Request, user: dict = Depends(current_user)):
    data = validate(ActivityIn, await parse_body(request))
    if data["entity_type"] not in ACTIVITY_TYPES:
        raise HTTPException(status_code=422, detail="Invalid record type")
    entity = await get_or_404(data["entity_type"], data["entity_id"])
    data["occurred_at"] = data.get("occurred_at") or utc_today()
    doc = {"id": new_id(), **data, "created_at": now_iso(), "by": user["email"]}
    await db.activities.insert_one(doc)
    if (entity.get("last_contacted_at") or "") < data["occurred_at"] and data["kind"] != "note":
        await db[data["entity_type"]].update_one({"id": data["entity_id"]},
                                                 {"$set": {"last_contacted_at": data["occurred_at"]}})
    doc.pop("_id", None)
    return doc


@router.delete("/activities/{item_id}")
async def delete_activity(item_id: str):
    res = await db.activities.delete_one({"id": item_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Activity not found")
    return {"ok": True}


# ---------- tasks ----------
async def _validate_task(request):
    data = validate(TaskIn, await parse_body(request))
    if data.get("entity_type"):
        if data["entity_type"] not in ACTIVITY_TYPES:
            raise HTTPException(status_code=422, detail="Invalid linked record type")
        await get_or_404(data["entity_type"], data["entity_id"])
    return data


async def _task_names(tasks):
    for t in tasks:
        if t.get("entity_id"):
            d = await db[t["entity_type"]].find_one({"id": t["entity_id"]}, PROJ)
            t["entity_name"] = display_name(t["entity_type"], d) if d else None
    return tasks


@router.get("/tasks")
async def list_tasks(status: Optional[str] = None, entity_id: Optional[str] = None):
    query = {k: v for k, v in {"status": status, "entity_id": entity_id}.items() if v}
    tasks = await db.tasks.find(query, {"_id": 0}).sort("due_date", 1).to_list(2000)
    return await _task_names(tasks)


@router.post("/tasks")
async def create_task(request: Request):
    data = await _validate_task(request)
    doc = {"id": new_id(), **data, "created_at": now_iso(), "updated_at": now_iso(), "completed_at": None}
    await db.tasks.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.put("/tasks/{item_id}")
async def update_task(item_id: str, request: Request):
    existing = await get_or_404("tasks", item_id)
    data = await _validate_task(request)
    data["updated_at"] = now_iso()
    if data["status"] == "done" and existing.get("status") != "done":
        data["completed_at"] = now_iso()
    elif data["status"] == "open":
        data["completed_at"] = None
    await db.tasks.update_one({"id": item_id}, {"$set": data})
    return await get_or_404("tasks", item_id)


@router.delete("/tasks/{item_id}")
async def delete_task(item_id: str):
    res = await db.tasks.delete_one({"id": item_id})
    if not res.deleted_count:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"ok": True}


# ---------- follow-ups ----------
def _bucket(due, today, week_end):
    if not due:
        return "no_date"
    if due < today:
        return "overdue"
    if due == today:
        return "today"
    return "this_week" if due <= week_end else "later"


async def build_followups(today: str) -> list:
    week_end = (date.fromisoformat(today) + timedelta(days=7)).isoformat()
    items = []
    for entity in ENTITY_NAMES:
        query = {"$or": [{"next_action": {"$nin": [None, ""]}}, {"next_action_due": {"$ne": None}}]}
        if entity == "opportunities":
            query["stage"] = {"$nin": ["declined", "withdrawn"]}
        docs = await db[entity].find(query, PROJ).to_list(5000)
        for d in docs:
            items.append({"kind": "record", "id": f"{entity}:{d['id']}", "entity_type": entity,
                          "entity_id": d["id"], "entity_name": display_name(entity, d),
                          "title": d.get("next_action") or "Follow up", "due": d.get("next_action_due"),
                          "segment": d.get("segment"),
                          "bucket": _bucket(d.get("next_action_due"), today, week_end)})
    for t in await _task_names(await db.tasks.find({"status": "open"}, {"_id": 0}).to_list(5000)):
        items.append({"kind": "task", "id": t["id"], "entity_type": t.get("entity_type"),
                      "entity_id": t.get("entity_id"), "entity_name": t.get("entity_name"),
                      "title": t["title"], "due": t.get("due_date"), "priority": t.get("priority"),
                      "notes": t.get("notes"), "task": t, "bucket": _bucket(t.get("due_date"), today, week_end)})
    items.sort(key=lambda x: (x["due"] is None, x["due"] or ""))
    return items


@router.get("/followups")
async def followups(today: Optional[str] = None):
    return await build_followups(_safe_today(today))


@router.post("/followups/complete")
async def complete_followup(body: CompleteIn, user: dict = Depends(current_user)):
    if body.entity_type not in ACTIVITY_TYPES:
        raise HTTPException(status_code=422, detail="Invalid record type")
    doc = await get_or_404(body.entity_type, body.entity_id)
    await db[body.entity_type].update_one({"id": body.entity_id}, {"$set": {
        "next_action": None, "next_action_due": None, "updated_at": now_iso()}})
    summary = f"Completed follow-up: {doc.get('next_action') or 'Follow up'}"
    if body.note:
        summary += f" – {body.note}"
    await db.activities.insert_one({"id": new_id(), "entity_type": body.entity_type, "entity_id": body.entity_id,
                                    "kind": "note", "summary": summary, "occurred_at": utc_today(),
                                    "created_at": now_iso(), "by": user["email"]})
    return {"ok": True}


def _safe_today(today):
    try:
        return date.fromisoformat(today).isoformat() if today else utc_today()
    except ValueError:
        raise HTTPException(status_code=422, detail="today must be YYYY-MM-DD")


# ---------- dashboard ----------
@router.get("/dashboard")
async def dashboard(today: Optional[str] = None):
    today = _safe_today(today)
    partners = await db.partners.find({}, {"_id": 0, "relationship_status": 1, "category": 1}).to_list(None)
    companies = await db.companies.find({}, {"_id": 0, "segment": 1}).to_list(None)
    opps = await db.opportunities.find({}, {"_id": 0, "stage": 1, "segment": 1, "requested_amount": 1,
                                             "expected_commission": 1, "received_commission": 1,
                                             "commission_status": 1, "funded_amount": 1}).to_list(None)
    stages = {s: {"count": 0, "amount": 0.0} for s in values("deal_stages")}
    seg_open = {"trades": 0, "general": 0}
    open_count, open_amount, expected_open, expected_unpaid, received, funded_volume = 0, 0.0, 0.0, 0.0, 0.0, 0.0
    for o in opps:
        st = o.get("stage", "lead")
        amt = o.get("requested_amount") or 0
        stages[st]["count"] += 1
        stages[st]["amount"] += amt
        if st not in CLOSED_STAGES:
            open_count += 1
            open_amount += amt
            expected_open += o.get("expected_commission") or 0
            seg_open[o.get("segment") or "general"] = seg_open.get(o.get("segment") or "general", 0) + 1
        if st == "funded":
            funded_volume += o.get("funded_amount") or amt
            if o.get("commission_status") != "paid":
                expected_unpaid += o.get("expected_commission") or 0
        if o.get("commission_status") == "paid":
            received += o.get("received_commission") or 0
    fus = await build_followups(today)
    recent = await db.activities.find({}, {"_id": 0}).sort([("created_at", -1)]).limit(8).to_list(8)
    for a in recent:
        d = await db[a["entity_type"]].find_one({"id": a["entity_id"]}, PROJ)
        a["entity_name"] = display_name(a["entity_type"], d) if d else None
    return {
        "today": today,
        "partners": {"total": len(partners),
                     "active": sum(1 for p in partners if p.get("relationship_status") == "active_partner"),
                     "by_status": _count(partners, "relationship_status"),
                     "by_category": _count(partners, "category")},
        "companies": {"total": len(companies), "by_segment": _count(companies, "segment")},
        "opportunities": {"total": len(opps), "open": open_count, "open_amount": open_amount,
                          "by_stage": stages, "open_by_segment": seg_open, "funded_volume": funded_volume},
        "commissions": {"expected_open": expected_open, "expected_funded_unpaid": expected_unpaid,
                        "received": received},
        "followups": {
            "overdue": [f for f in fus if f["bucket"] == "overdue"],
            "today": [f for f in fus if f["bucket"] == "today"],
            "this_week": [f for f in fus if f["bucket"] == "this_week"],
        },
        "recent_activity": recent,
    }


def _count(items, field):
    out = {}
    for i in items:
        k = i.get(field) or "unknown"
        out[k] = out.get(k, 0) + 1
    return out


# ---------- export ----------
EXPORTABLE = ENTITY_NAMES + ["tasks", "activities", "research_logs"]


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return "; ".join(v)
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + v
    return v


@router.get("/export/{name}")
async def export(name: str, fmt: str = Query("csv", pattern="^(csv|json)$")):
    if name not in EXPORTABLE:
        raise HTTPException(status_code=404, detail="Unknown export")
    docs = await db[name].find({}, PROJ).sort("created_at", 1).to_list(None)
    stamp = utc_today()
    if fmt == "json":
        return Response(json.dumps(docs, indent=2, default=str), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="lenddesk-{name}-{stamp}.json"'})
    cols = []
    for d in docs:
        cols += [k for k in d if k not in cols]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols or ["id"])
    writer.writeheader()
    for d in docs:
        writer.writerow({k: _cell(d.get(k)) for k in cols})
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="lenddesk-{name}-{stamp}.csv"'})


# ---------- register generic routes ----------
for _e in ENTITY_NAMES:
    router.add_api_route(f"/{_e}", make_list(_e), methods=["GET"])
    router.add_api_route(f"/{_e}", make_create(_e), methods=["POST"])
    router.add_api_route(f"/{_e}/{{item_id}}", make_get(_e), methods=["GET"])
    router.add_api_route(f"/{_e}/{{item_id}}", make_update(_e), methods=["PUT"])
    router.add_api_route(f"/{_e}/{{item_id}}", make_delete(_e), methods=["DELETE"])
    if _e in MERGEABLE:
        router.add_api_route(f"/{_e}/{{item_id}}/merge", make_merge(_e), methods=["POST"])
