import asyncio

import httpx

from app.tms.client import TMSClient, TMSUnavailable, idempotency_key


async def no_sleep(_):
    return None


def make_client(handler, key="k-test", retries=5):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return TMSClient(api_key=key, base_url="http://tms", http=http,
                     max_retries=retries, sleep=no_sleep)


def test_retries_5xx_then_succeeds():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(500 if len(calls) < 3 else 200, json={"ok": True})

    assert asyncio.run(make_client(handler, "k1").get_shipment("A1")) == {"ok": True}
    assert len(calls) == 3


def test_429_uses_retry_after():
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    assert asyncio.run(make_client(handler, "k2").get_shipment("A1")) == {"ok": True}


def test_write_retry_reuses_same_idempotency_key():
    keys = []

    def handler(req):
        keys.append(req.headers["Idempotency-Key"])
        return httpx.Response(500 if len(keys) < 3 else 200, json={"ok": True})

    asyncio.run(make_client(handler, "k3").reattempt(
        "A1", "N1", "2026-12-24", "morning"))
    assert len(keys) == 3 and len(set(keys)) == 1


def test_gives_up_after_max_retries():
    def handler(req):
        return httpx.Response(500)

    try:
        asyncio.run(make_client(handler, "k4", retries=2).get_shipment("A1"))
        assert False, "should have raised"
    except TMSUnavailable:
        pass


def test_pagination_follows_next_page():
    def handler(req):
        page = int(req.url.params["page"])
        return httpx.Response(200, json={
            "data": [{"ndr_id": f"N{page}"}],
            "next_page": page + 1 if page < 3 else None})

    async def run():
        return [e["ndr_id"] async for e in make_client(handler, "k5").iter_ndrs()]

    assert asyncio.run(run()) == ["N1", "N2", "N3"]


def test_key_differs_when_details_differ():
    a = idempotency_key("A1", "N1", "reattempt", {"date": "2026-12-24"})
    b = idempotency_key("A1", "N1", "reattempt", {"date": "2026-12-25"})
    assert a != b
