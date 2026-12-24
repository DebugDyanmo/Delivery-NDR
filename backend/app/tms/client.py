import asyncio
import hashlib
import json
import random
import time
from collections import deque

import httpx

from app.config import settings


class TMSError(Exception):
    """Non-retryable error: the TMS rejected the request (4xx)."""

    def __init__(self, status: int, body):
        super().__init__(f"TMS {status}: {body}")
        self.status = status
        self.body = body


class TMSUnavailable(Exception):
    """Retries exhausted. The outcome of a write is UNKNOWN, not failed."""


class RateLimiter:
    """Sliding window: at most `limit` calls per `window` seconds."""

    def __init__(self, limit: int = 28, window: float = 60.0):
        self.limit = limit
        self.window = window
        self.calls: deque[float] = deque()
        self.lock = asyncio.Lock()
        self.blocked_until = 0.0

    async def acquire(self, reserve: int = 0) -> None:
        limit = self.limit - reserve
        while True:
            async with self.lock:
                now = time.monotonic()
                while self.calls and now - self.calls[0] >= self.window:
                    self.calls.popleft()
                wait = max(self.blocked_until - now, 0.0)
                if wait == 0.0:
                    if len(self.calls) < limit:
                        self.calls.append(now)
                        return
                    wait = self.window - (now - self.calls[len(self.calls) - limit])
            await asyncio.sleep(wait)

    def penalize(self, seconds: float) -> None:
        self.blocked_until = max(self.blocked_until, time.monotonic() + seconds)


# One limiter per API key (the eval hook brings its own key).
_limiters: dict[str, RateLimiter] = {}


def limiter_for(api_key: str) -> RateLimiter:
    k = hashlib.sha256(api_key.encode()).hexdigest()
    return _limiters.setdefault(k, RateLimiter())


def idempotency_key(awb: str, ndr_id: str, action: str, payload: dict, seq: int = 0) -> str:
    """Same action + same details => same key, on every retry."""
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    raw = f"{awb}|{ndr_id}|{action}|{canon}"
    if seq:  # A -> B -> A must be a new write, not a replay of the first A
        raw += f"|{seq}"
    return hashlib.sha256(raw.encode()).hexdigest()


class TMSClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 http: httpx.AsyncClient | None = None, max_retries: int = 5,
                 sleep=asyncio.sleep):
        self.api_key = api_key or settings.tms_api_key
        self.base_url = (base_url or settings.tms_base_url).rstrip("/")
        self.http = http or httpx.AsyncClient(timeout=15)
        self.max_retries = max_retries
        self.sleep = sleep
        self.limiter = limiter_for(self.api_key)

    async def _request(self, method: str, path: str, *, params=None,
                       body=None, idem_key: str | None = None, reserve: int = 0):
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if idem_key:
            headers["Idempotency-Key"] = idem_key  # fixed before the loop
        for attempt in range(self.max_retries + 1):
            await self.limiter.acquire(reserve)
            try:
                resp = await self.http.request(
                    method, self.base_url + path, params=params,
                    json=body, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError):
                await self.sleep(self._backoff(attempt))
                continue
            if resp.status_code == 429:
                wait = float(resp.headers.get("Retry-After", 1))
                self.limiter.penalize(wait)
                await self.sleep(wait)
                continue
            if resp.status_code >= 500:
                await self.sleep(self._backoff(attempt))
                continue
            if resp.status_code >= 400:
                try:
                    detail = resp.json()
                except ValueError:
                    detail = resp.text
                raise TMSError(resp.status_code, detail)
            return resp.json() if resp.content else {}
        raise TMSUnavailable(f"{method} {path} failed after retries")

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(0.5 * 2 ** attempt, 8.0) + random.uniform(0, 0.25)

    # ---- reads ----
    async def iter_ndrs(self, status: str = "open", per_page: int = 50):
        page = 1
        while page:
            data = await self._request("GET", "/v1/ndr", params={
                "status": status, "page": page, "per_page": per_page}, reserve=8)
            for event in data["data"]:
                yield event
            page = data.get("next_page")

    async def get_ndr_by_awb(self, awb: str) -> dict | None:
        data = await self._request("GET", "/v1/ndr", params={"awb": awb})
        return data["data"][0] if data.get("data") else None

    async def get_shipment(self, awb: str):
        return await self._request("GET", f"/v1/shipments/{awb}")

    async def check_pincode(self, pincode: str):
        return await self._request("GET", f"/v1/pincodes/{pincode}")

    # ---- writes (all idempotent) ----
    async def _write(self, awb, ndr_id, action, path, payload, seq=0):
        key = idempotency_key(awb, ndr_id, action, payload, seq)
        return await self._request("POST", f"/v1/shipments/{awb}/{path}",
                                   body=payload, idem_key=key)

    async def reattempt(self, awb, ndr_id, date, slot, note="", seq=0):
        return await self._write(awb, ndr_id, "reattempt", "reattempt",
                                 {"date": date, "slot": slot, "note": note}, seq)

    async def update_address(self, awb, ndr_id, line1, landmark, city, pincode, seq=0):
        return await self._write(awb, ndr_id, "address", "address", {
            "line1": line1, "landmark": landmark, "city": city,
            "pincode": pincode}, seq)

    async def switch_to_prepaid(self, awb, ndr_id, seq=0):
        return await self._write(awb, ndr_id, "prepaid", "payment-mode",
                                 {"mode": "prepaid"}, seq)

    async def confirm_rto(self, awb, ndr_id, reason, seq=0):
        return await self._write(awb, ndr_id, "rto", "rto", {"reason": reason}, seq)

    async def opt_out(self, awb, ndr_id, seq=0):
        return await self._write(awb, ndr_id, "opt_out", "opt-out", {}, seq)
