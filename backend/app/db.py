from motor.motor_asyncio import AsyncIOMotorClient

from .config import MONGO_DB, MONGO_URI

client = AsyncIOMotorClient(MONGO_URI, serverSelectionTimeoutMS=3000)
db = client[MONGO_DB]
repos = db["repos"]      # one document per uploaded repo (metadata + static analysis)
outputs = db["outputs"]  # cached AI results: (repo_id, kind) -> data


async def init_indexes() -> None:
    await outputs.create_index([("repo_id", 1), ("kind", 1)], unique=True)
