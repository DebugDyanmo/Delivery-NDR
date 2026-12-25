"""Storage. MongoStore for real use, MemoryStore for tests and local dev without a database."""
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MemoryStore:
    def __init__(self):
        self.convs, self.msgs, self.evts, self.optouts = {}, [], [], set()

    async def setup(self): ...
    async def get_conv(self, cid): return self.convs.get(cid)
    async def put_conv(self, doc): self.convs[doc["_id"]] = doc

    async def find_conv(self, tenant, awb, ndr_id):
        return next((d for d in self.convs.values()
                     if (d["tenant"], d["awb"], d["ndr_id"]) == (tenant, awb, ndr_id)), None)

    async def list_conv(self, flt=None, limit=200):
        flt = flt or {}
        docs = [d for d in self.convs.values()
                if all(d.get(k) == v for k, v in flt.items() if k != "q")
                and (not flt.get("q") or flt["q"].lower() in d["awb"].lower())]
        return sorted(docs, key=lambda d: d["updated_at"], reverse=True)[:limit]

    async def add_message(self, cid, role, text):
        self.msgs.append({"conv_id": cid, "role": role, "text": text, "at": utcnow()})

    async def messages(self, cid):
        return [m for m in self.msgs if m["conv_id"] == cid]

    async def add_event(self, cid, awb, event, detail):
        self.evts.append({"conv_id": cid, "awb": awb, "event": event, "detail": detail, "at": utcnow()})

    async def events(self, cid): return [e for e in self.evts if e["conv_id"] == cid]
    async def events_by_awb(self, awb): return [e for e in self.evts if e["awb"] == awb]
    async def optout_has(self, h): return h in self.optouts
    async def optout_add(self, h): self.optouts.add(h)


class MongoStore:
    def __init__(self, uri: str, dbname: str):
        from motor.motor_asyncio import AsyncIOMotorClient
        self.db = AsyncIOMotorClient(uri, tz_aware=True, serverSelectionTimeoutMS=8000)[dbname]

    async def setup(self):
        await self.db.conversations.create_index([("tenant", 1), ("awb", 1), ("ndr_id", 1)], unique=True)
        await self.db.conversations.create_index("state")
        await self.db.messages.create_index([("conv_id", 1), ("at", 1)])
        await self.db.events.create_index([("conv_id", 1), ("at", 1)])
        await self.db.events.create_index("awb")
        await self.db.opt_outs.create_index("hash", unique=True)

    async def get_conv(self, cid): return await self.db.conversations.find_one({"_id": cid})
    async def put_conv(self, doc): await self.db.conversations.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    async def find_conv(self, tenant, awb, ndr_id):
        return await self.db.conversations.find_one({"tenant": tenant, "awb": awb, "ndr_id": ndr_id})

    async def list_conv(self, flt=None, limit=200):
        flt = dict(flt or {})
        q = flt.pop("q", None)
        if q:
            flt["awb"] = {"$regex": q, "$options": "i"}
        return await self.db.conversations.find(flt).sort("updated_at", -1).to_list(limit)

    async def add_message(self, cid, role, text):
        await self.db.messages.insert_one({"conv_id": cid, "role": role, "text": text, "at": utcnow()})

    async def messages(self, cid):
        return await self.db.messages.find({"conv_id": cid}).sort("at", 1).to_list(1000)

    async def add_event(self, cid, awb, event, detail):
        await self.db.events.insert_one({"conv_id": cid, "awb": awb, "event": event,
                                         "detail": detail, "at": utcnow()})

    async def events(self, cid):
        return await self.db.events.find({"conv_id": cid}).sort("at", 1).to_list(1000)

    async def events_by_awb(self, awb):
        return await self.db.events.find({"awb": awb}).sort("at", 1).to_list(1000)

    async def optout_has(self, h): return bool(await self.db.opt_outs.find_one({"hash": h}))

    async def optout_add(self, h):
        await self.db.opt_outs.update_one({"hash": h}, {"$set": {"hash": h, "at": utcnow()}}, upsert=True)


def make_store(uri: str, dbname: str):
    return MongoStore(uri, dbname) if uri else MemoryStore()
