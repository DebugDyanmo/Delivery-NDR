"""Orchestrator: ties the state machine to the TMS, the database and the timeline.
All the decisions live in app/agent/machine.py; this file only does the I/O around them."""
import asyncio
import logging
import dataclasses
import hashlib
import uuid
from datetime import datetime, timezone

from app import pii
from app.agent import machine, nlu
from app.agent.machine import IST, Conversation
from app.store import utcnow
from app.tms.client import TMSClient, TMSError, TMSUnavailable

RESCUED = {"reattempt", "address", "prepaid"}   # shipments saved from RTO
OPEN_STATES = ("collecting", "confirming")
LIVE_RETRIES = 2          # quick attempts while the customer is waiting
MAX_PENDING_ROUNDS = 10   # worker rounds (30 s apart) before a person takes over


def tenant_of(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:12]


class Service:
    def __init__(self, store, tms_factory=None, default_key: str = "",
                 clock=None, reminder_after: int = 900):
        self.store = store
        self.default_key = default_key
        self.tms_factory = tms_factory or (lambda key: TMSClient(api_key=key))
        self.clock = clock or (lambda: datetime.now(IST))
        self.reminder_after = reminder_after
        self._clients, self._locks = {}, {}

    def tms(self, key, retries=None):
        k = (key, retries)
        if k not in self._clients:
            client = self.tms_factory(key)
            if retries is not None and hasattr(client, "max_retries"):
                client.max_retries = retries
            self._clients[k] = client
        return self._clients[k]

    def _lock(self, cid):
        return self._locks.setdefault(cid, asyncio.Lock())

    # ---------- starting ----------
    async def start_conversation(self, awb: str, api_key: str | None = None):
        key = api_key or self.default_key
        ndr = await self.tms(key).get_ndr_by_awb(awb)
        if not ndr:
            raise LookupError(f"no NDR for {awb}")
        return await self.start_from_ndr(ndr, key)

    async def poll_new(self, max_new: int = 50) -> int:
        """Contact customers whose NDR has no conversation yet."""
        key, started = self.default_key, 0
        async for ndr in self.tms(key).iter_ndrs("open"):
            if started >= max_new:
                break
            try:
                if await self.store.find_conv(tenant_of(key), ndr["awb"], ndr["ndr_id"]):
                    continue
                _, msgs = await self.start_from_ndr(ndr, key)
                started += bool(msgs)
            except Exception as e:  # one bad event must not stop the rest
                logging.getLogger("ndr").error("poll skipped an NDR: %s", type(e).__name__)
        return started

    async def start_from_ndr(self, ndr: dict, key: str):
        # the poller and a chat request must not both start the same NDR
        async with self._lock(f"start:{tenant_of(key)}:{ndr['awb']}:{ndr['ndr_id']}"):
            return await self._start(ndr, key)

    async def _start(self, ndr: dict, key: str):
        tenant = tenant_of(key)
        existing = await self.store.find_conv(tenant, ndr["awb"], ndr["ndr_id"])
        if existing:  # same NDR twice: reuse, never contact twice
            msgs = [m["text"] for m in await self.store.messages(existing["_id"]) if m["role"] == "bot"]
            return existing["_id"], msgs[:1]
        cust = ndr.get("customer") or {}
        phone_hash = pii.hash_phone(cust.get("phone", ""))
        c, opening = machine.start(ndr)
        cid, now = uuid.uuid4().hex[:12], utcnow()
        doc = {"_id": cid, "tenant": tenant, "api_key": key, "awb": ndr["awb"], "ndr_id": ndr["ndr_id"],
               "brand": ndr.get("brand", ""), "reason": ndr["reason_code"],
               "city": (ndr.get("address") or {}).get("city", ""),
               "customer_name": (cust.get("name") or "").split(" ")[0],
               "phone_masked": pii.show_phone(cust.get("phone", "")), "phone_hash": phone_hash,
               "owner": "bot", "outcome": None, "pending": None, "resume_state": None,
               "contacted": True, "created_at": now, "last_bot_at": now, "resolved_at": None}
        if await self.store.optout_has(phone_hash):  # opted out earlier: do not contact
            c.state, opening, doc["contacted"] = "opted_out", [], False
        self._sync(doc, c)
        await self.store.put_conv(doc)
        await self.store.add_event(cid, doc["awb"], "CONVERSATION_STARTED",
                                   {"reason": doc["reason"], "contacted": doc["contacted"]})
        for m in opening:
            await self.store.add_message(cid, "bot", m)
        return cid, opening

    @staticmethod
    def _sync(doc, c):
        doc["conv"] = dataclasses.asdict(c)
        doc["state"] = c.state
        doc["updated_at"] = utcnow()

    # ---------- a customer message ----------
    async def handle_message(self, cid: str, text: str, msg_id: str | None = None):
        async with self._lock(cid):  # one message at a time per conversation
            doc = await self.store.get_conv(cid)
            if not doc:
                raise KeyError(cid)
            c = Conversation(**doc["conv"])
            before = c.state
            await self.store.add_message(cid, "customer", pii.mask_phone(text))
            await self.store.add_event(cid, doc["awb"], "CUSTOMER_MESSAGE", {"chars": len(text)})
            pins = await self._check_pins(doc, text)
            replies, action = machine.step(c, text, self.clock(),
                                           pin_ok=lambda p: pins.get(p, False), msg_id=msg_id)
            out = list(replies)
            if action:
                out += await self._perform(doc, c, action)
            await self._finish(doc, c, before, out)
            return out

    async def _check_pins(self, doc, text):
        res = {}
        for p in set(nlu.PIN.findall(nlu.PHONE.sub(" ", text))):
            if len(p) != 6:
                continue
            try:
                info = await self.tms(doc["api_key"]).check_pincode(p)
                res[p] = bool(info.get("valid") and info.get("serviceable"))
            except TMSError:
                res[p] = False
            except TMSUnavailable:  # cannot verify: do not block the customer
                res[p] = True
                await self.store.add_event(doc["_id"], doc["awb"], "PINCODE_CHECK_SKIPPED", {})
        return res

    async def _perform(self, doc, c, action):
        """Do the TMS write. The key depends on (awb, ndr, action, details, seq), so every
        retry of this write reuses the same key and can never book twice."""
        t, seq, tms = action["type"], action["seq"], self.tms(doc["api_key"], retries=LIVE_RETRIES)
        awb, ndr = doc["awb"], doc["ndr_id"]
        try:
            if t == "opt_out":
                await self.store.optout_add(doc["phone_hash"])  # our own list comes first
                await self.store.add_event(doc["_id"], awb, "OPTED_OUT", {})
                doc["outcome"] = "opt_out"
                await tms.opt_out(awb, ndr, seq=seq)
                return []
            if t == "reattempt":
                res = await tms.reattempt(awb, ndr, action["date"], action["slot"], "", seq=seq)
            elif t == "address":
                res = await tms.update_address(awb, ndr, action["line1"], action.get("landmark", "-"),
                                               doc["city"], action["pincode"], seq=seq)
            elif t == "prepaid":
                res = await tms.switch_to_prepaid(awb, ndr, seq=seq)
            elif t == "rto":
                res = await tms.confirm_rto(awb, ndr, "customer_request", seq=seq)
            else:
                raise ValueError(f"unknown action {t}")
        except TMSError as e:
            if t == "opt_out":
                return []
            body = e.body if isinstance(e.body, dict) else {}
            code = (body.get("error") or {}).get("code", "ERROR")
            await self.store.add_event(doc["_id"], awb, "TMS_WRITE_REJECTED", {"type": t, "code": code})
            return machine.write_rejected(c, code)
        except TMSUnavailable:
            doc["pending"] = action  # outcome unknown: retried later with the SAME key
            await self.store.add_event(doc["_id"], awb, "TMS_WRITE_UNKNOWN", {"type": t, "seq": seq})
            return [] if t == "opt_out" else machine.write_result(c, False)
        doc["pending"], doc["outcome"], doc["resolved_at"] = None, t, utcnow()
        doc["pending_tries"] = 0
        await self.store.add_event(doc["_id"], awb, "TMS_WRITE_OK", {"type": t, "seq": seq})
        out = machine.write_result(c, True)
        link = (res or {}).get("payment_link")
        if t == "prepaid" and link:
            out.append(f"Payment link: {link}")
        return out

    async def _finish(self, doc, c, before, out):
        for m in out:
            await self.store.add_message(doc["_id"], "bot", m)
            await self.store.add_event(doc["_id"], doc["awb"], "BOT_REPLY", {})
        if out:
            doc["last_bot_at"] = utcnow()
        if c.state != before:
            await self.store.add_event(doc["_id"], doc["awb"], "STATE_CHANGED", {"from": before, "to": c.state})
        self._sync(doc, c)
        await self.store.put_conv(doc)

    # ---------- background work ----------
    async def retry_pending(self):
        """Retry writes whose outcome was unknown. Same key => safe even if the first one landed."""
        for doc in await self.store.list_conv({}, limit=100000):
            if not doc.get("pending"):
                continue
            async with self._lock(doc["_id"]):
                doc = await self.store.get_conv(doc["_id"])
                if not doc or not doc.get("pending"):
                    continue
                c = Conversation(**doc["conv"])
                before, action = c.state, doc["pending"]
                out = await self._perform(doc, c, action)
                if doc.get("pending") == action:  # still unknown
                    doc["pending_tries"] = doc.get("pending_tries", 0) + 1
                    if doc["pending_tries"] < MAX_PENDING_ROUNDS:
                        self._sync(doc, c)
                        await self.store.put_conv(doc)
                        continue  # try again next round, same key
                    out = machine.write_rejected(c, "TMS_UNAVAILABLE")  # hands over to ops
                    doc["gave_up"], doc["pending"] = action, None
                    await self.store.add_event(doc["_id"], doc["awb"], "TMS_WRITE_GAVE_UP",
                                               {"type": action["type"], "rounds": doc["pending_tries"]})
                await self._finish(doc, c, before, out)

    async def sweep_silence(self):
        """One reminder after silence, then hand over to ops."""
        now = utcnow()
        for doc in await self.store.list_conv({}, limit=100000):
            if doc["state"] not in OPEN_STATES or doc["owner"] != "bot":
                continue
            if (now - doc["last_bot_at"]).total_seconds() < self.reminder_after:
                continue
            async with self._lock(doc["_id"]):
                doc = await self.store.get_conv(doc["_id"])
                if doc["state"] not in OPEN_STATES or doc["owner"] != "bot":
                    continue
                c = Conversation(**doc["conv"])
                before, reminded = c.state, c.reminded
                out = machine.on_silence(c)
                await self.store.add_event(doc["_id"], doc["awb"],
                                           "REMINDER_SENT" if (out and not reminded) else "NO_REPLY_HANDOFF", {})
                doc["last_bot_at"] = now
                await self._finish(doc, c, before, out)

    # ---------- humans ----------
    async def takeover(self, cid, agent="ops"):
        async with self._lock(cid):
            doc = await self.store.get_conv(cid)
            if not doc:
                raise KeyError(cid)
            c = Conversation(**doc["conv"])
            if c.state != "human":
                doc["resume_state"] = c.state
                c.state, doc["owner"] = "human", "human"
                await self.store.add_event(cid, doc["awb"], "HUMAN_TAKEOVER", {"agent": agent})
            self._sync(doc, c)
            await self.store.put_conv(doc)

    async def human_reply(self, cid, text, agent="ops"):
        async with self._lock(cid):
            doc = await self.store.get_conv(cid)
            if not doc:
                raise KeyError(cid)
            if doc["owner"] != "human":
                raise PermissionError("take over the conversation first")
            await self.store.add_message(cid, "human", text)
            await self.store.add_event(cid, doc["awb"], "HUMAN_MESSAGE", {"agent": agent})
            doc["updated_at"] = utcnow()
            await self.store.put_conv(doc)

    async def release(self, cid):
        async with self._lock(cid):
            doc = await self.store.get_conv(cid)
            if not doc:
                raise KeyError(cid)
            c = Conversation(**doc["conv"])
            if c.state == "human":
                c.state, doc["owner"] = doc.get("resume_state") or "collecting", "bot"
                doc["last_bot_at"] = utcnow()
                await self.store.add_event(cid, doc["awb"], "HUMAN_RELEASED", {})
            self._sync(doc, c)
            await self.store.put_conv(doc)

    # ---------- ops data ----------
    async def metrics(self):
        docs = await self.store.list_conv({}, limit=100000)
        contacted = [d for d in docs if d.get("contacted")]
        resolved = [d for d in docs if d.get("outcome") in RESCUED | {"rto"}]
        rescued = [d for d in docs if d.get("outcome") in RESCUED]
        secs = [(d["resolved_at"] - d["created_at"]).total_seconds() for d in resolved if d.get("resolved_at")]
        by_state = {}
        for d in docs:
            by_state[d["state"]] = by_state.get(d["state"], 0) + 1
        return {"contacted": len(contacted), "resolved": len(resolved), "rescued": len(rescued),
                "rescued_pct": round(100 * len(rescued) / len(contacted), 1) if contacted else 0.0,
                "avg_time_to_resolve_sec": round(sum(secs) / len(secs), 1) if secs else None,
                "opted_out": by_state.get("opted_out", 0), "handed_to_ops": by_state.get("ops", 0),
                "by_state": by_state}
