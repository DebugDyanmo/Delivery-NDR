import asyncio
from datetime import datetime

import pytest

from app.agent.machine import IST
from app.service import Service
from app.store import MemoryStore
from app.tms.client import TMSError, TMSUnavailable

MON = datetime(2026, 12, 21, 10, tzinfo=IST)
NDR = {"ndr_id": "N1", "awb": "A1", "brand": "Plum", "reason_code": "CUSTOMER_NOT_REACHABLE",
       "cod_amount": 499, "customer": {"name": "Sneha Yadav", "phone": "9215336851",
                                       "preferred_language": None},
       "address": {"line1": "1 Road", "city": "Delhi", "pincode": "110033"}}


class FakeTMS:
    def __init__(self):
        self.calls, self.fail = [], []

    async def get_ndr_by_awb(self, awb): return dict(NDR) if awb == "A1" else None
    async def check_pincode(self, p): return {"valid": True, "serviceable": p != "999999"}

    async def _do(self, name, seq, *a):
        self.calls.append((name, seq))
        if self.fail:
            raise self.fail.pop(0)
        return {"payment_link": None}

    async def reattempt(self, awb, ndr, date, slot, note="", seq=0): return await self._do("reattempt", seq)
    async def update_address(self, *a, seq=0): return await self._do("address", seq)
    async def switch_to_prepaid(self, awb, ndr, seq=0): return await self._do("prepaid", seq)
    async def confirm_rto(self, awb, ndr, reason, seq=0): return await self._do("rto", seq)
    async def opt_out(self, awb, ndr, seq=0): return await self._do("opt_out", seq)


def make():
    fake = FakeTMS()
    return Service(MemoryStore(), lambda k: fake, default_key="k", clock=lambda: MON), fake


def run(coro):
    return asyncio.run(coro)


def test_double_yes_writes_once():
    async def go():
        svc, fake = make()
        cid, first = await svc.start_conversation("A1")
        assert first
        await svc.handle_message(cid, "tomorrow evening")
        await asyncio.gather(svc.handle_message(cid, "yes"), svc.handle_message(cid, "yes"))
        return fake.calls
    assert run(go()) == [("reattempt", 1)]


def test_stop_opts_out_and_blocks_new_contact():
    async def go():
        svc, fake = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.handle_message(cid, "STOP")
        svc2 = Service(svc.store, lambda k: fake, default_key="other", clock=lambda: MON)
        _, msgs = await svc2.start_conversation("A1")  # same phone, new tenant
        return fake.calls, msgs
    calls, msgs = run(go())
    assert ("opt_out", 1) in calls and msgs == []


def test_rejected_write_asks_again():
    async def go():
        svc, fake = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.handle_message(cid, "tomorrow evening")
        fake.fail = [TMSError(422, {"error": {"code": "SUNDAY"}})]
        out = await svc.handle_message(cid, "yes")
        return out, (await svc.store.get_conv(cid))["state"]
    out, st = run(go())
    assert st == "collecting" and out


def test_unknown_write_is_retried_with_same_seq():
    async def go():
        svc, fake = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.handle_message(cid, "tomorrow evening")
        fake.fail = [TMSUnavailable("x")]
        await svc.handle_message(cid, "yes")
        assert (await svc.store.get_conv(cid))["pending"]
        await svc.retry_pending()
        doc = await svc.store.get_conv(cid)
        return fake.calls, doc["state"], doc["outcome"]
    calls, st, outcome = run(go())
    assert calls == [("reattempt", 1), ("reattempt", 1)] and st == "resolved" and outcome == "reattempt"


def test_human_takeover_silences_bot():
    async def go():
        svc, _ = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.takeover(cid)
        out = await svc.handle_message(cid, "tomorrow evening")
        await svc.human_reply(cid, "Hello, this is Priya from ops")
        return out, [m["role"] for m in await svc.store.messages(cid)]
    out, roles = run(go())
    assert out == [] and roles[-1] == "human"


def test_metrics_and_unknown_awb():
    async def go():
        svc, _ = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.handle_message(cid, "tomorrow evening")
        await svc.handle_message(cid, "yes")
        with pytest.raises(LookupError):
            await svc.start_conversation("NOPE")
        return await svc.metrics()
    m = run(go())
    assert m["contacted"] == 1 and m["rescued"] == 1 and m["rescued_pct"] == 100.0


def test_poll_contacts_each_ndr_once():
    class Feed(FakeTMS):
        async def iter_ndrs(self, status="open"):
            for i in (1, 2, 3):
                yield dict(NDR, ndr_id=f"N{i}", awb=f"A{i}")

    async def go():
        svc = Service(MemoryStore(), lambda k: Feed(), default_key="k", clock=lambda: MON)
        return await svc.poll_new(2), await svc.poll_new(2), await svc.poll_new(2)
    assert run(go()) == (2, 1, 0)
