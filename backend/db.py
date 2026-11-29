import os
import uuid
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient

client = AsyncIOMotorClient(os.environ['MONGO_URL'])
db = client[os.environ['DB_NAME']]
PROJ = {'_id': 0, 'dedupe': 0}

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()

def new_id() -> str:
    return str(uuid.uuid4())
