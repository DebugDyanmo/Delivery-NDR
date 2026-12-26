import asyncio

from test_service import make

from app.tms.client import TMSUnavailable


def test_gives_up_after_many_rounds_and_hands_to_ops():
    async def go():
        svc, fake = make()
        cid, _ = await svc.start_conversation("A1")
        await svc.handle_message(cid, "tomorrow evening")
        fake.fail = [TMSUnavailable("down")] * 100
        await svc.handle_message(cid, "yes")
        for _ in range(12):
            await svc.retry_pending()
        doc = await svc.store.get_conv(cid)
        events = [e["event"] for e in await svc.store.events(cid)]
        return doc, events

    doc, events = asyncio.run(go())
    assert doc["state"] == "ops" and doc["pending"] is None
    assert "TMS_WRITE_GAVE_UP" in events
