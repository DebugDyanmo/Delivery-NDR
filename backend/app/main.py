import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import pii
from app.config import settings
from app.service import Service
from app.store import make_store
from app.tms.client import TMSError, TMSUnavailable

logging.basicConfig(level=logging.INFO)
for h in logging.getLogger().handlers:
    h.addFilter(pii.PiiLogFilter())  # M6: nothing personal reaches the logs
log = logging.getLogger("ndr")

state: dict = {}


async def worker(svc: Service):
    while True:
        try:
            await svc.retry_pending()
            await svc.sweep_silence()
        except Exception as e:  # keep the loop alive
            log.error("worker error: %s", type(e).__name__)
        await asyncio.sleep(settings.worker_interval_seconds)


async def poller(svc: Service):
    while True:
        try:
            log.info("poll started %s conversations", await svc.poll_new(settings.poll_max_new))
        except Exception as e:
            log.error("poll error: %s", type(e).__name__)
        await asyncio.sleep(settings.poll_minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = make_store(settings.mongodb_uri, settings.mongodb_db)
    await store.setup()
    svc = Service(store, default_key=settings.tms_api_key, reminder_after=settings.reminder_after_seconds)
    state["svc"] = svc
    task = asyncio.create_task(worker(svc))
    polling = asyncio.create_task(poller(svc)) if settings.poll_minutes > 0 else None
    yield
    task.cancel()
    if polling:
        polling.cancel()


app = FastAPI(title="Delivery-NDR", lifespan=lifespan)
basic = HTTPBasic()


def svc() -> Service:
    return state["svc"]


def ops_auth(cred: HTTPBasicCredentials = Depends(basic)):
    ok = secrets.compare_digest(cred.username, settings.ops_user) and \
        secrets.compare_digest(cred.password, settings.ops_password)
    if not ok:
        raise HTTPException(401, "bad credentials", headers={"WWW-Authenticate": "Basic"})
    return cred.username


def iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def summary(d: dict) -> dict:
    return {"id": d["_id"], "awb": d["awb"], "brand": d["brand"], "reason": d["reason"],
            "state": d["state"], "owner": d["owner"], "outcome": d["outcome"],
            "customer": d["customer_name"], "phone": d["phone_masked"],
            "amount": d["conv"].get("amount"), "lang": d["conv"].get("lang"),
            "created_at": iso(d["created_at"]), "updated_at": iso(d["updated_at"]),
            "resolved_at": iso(d["resolved_at"]), "pending_write": bool(d.get("pending"))}


def texts(msgs):
    return {"messages": [{"text": m} for m in msgs]}


async def guarded(coro):
    try:
        return await coro
    except LookupError as e:
        raise HTTPException(404, str(e))
    except KeyError:
        raise HTTPException(404, "conversation not found")
    except PermissionError as e:
        raise HTTPException(409, str(e))
    except TMSError as e:
        raise HTTPException(502, f"TMS rejected the request ({e.status})")
    except TMSUnavailable:
        raise HTTPException(503, "TMS unavailable, try again")


class StartBody(BaseModel):
    awb: str
    tms_api_key: str | None = None


class MsgBody(BaseModel):
    text: str
    id: str | None = None


@app.get("/api/health")
async def health():
    return {"ok": True}


# ---- automated test hooks: keep these exactly (enabled with EVAL_HOOKS=1) ----
if settings.eval_hooks:
    @app.post("/api/eval/conversations")
    async def eval_start(b: StartBody):
        cid, msgs = await guarded(svc().start_conversation(b.awb, b.tms_api_key))
        return {"conversation_id": cid, **texts(msgs)}

    @app.post("/api/eval/conversations/{cid}/messages")
    async def eval_message(cid: str, b: MsgBody):
        return texts(await guarded(svc().handle_message(cid, b.text, b.id)))


# ---- customer web chat (WhatsApp-style page talks to these) ----
@app.post("/api/chat/start")
async def chat_start(b: StartBody):
    cid, msgs = await guarded(svc().start_conversation(b.awb))  # default key only
    return {"conversation_id": cid, **texts(msgs)}


@app.post("/api/chat/{cid}/messages")
async def chat_send(cid: str, b: MsgBody):
    return texts(await guarded(svc().handle_message(cid, b.text, b.id)))


@app.get("/api/chat/{cid}/messages")
async def chat_poll(cid: str):
    doc = await svc().store.get_conv(cid)
    if not doc:
        raise HTTPException(404, "conversation not found")
    msgs = await svc().store.messages(cid)
    return {"state": doc["state"], "messages": [{"role": m["role"], "text": m["text"], "at": iso(m["at"])} for m in msgs]}


# ---- ops console API ----
@app.get("/api/ops/conversations")
async def ops_list(state: str | None = None, reason: str | None = None, owner: str | None = None,
                   outcome: str | None = None, q: str | None = None, _=Depends(ops_auth)):
    flt = {k: v for k, v in dict(state=state, reason=reason, owner=owner, outcome=outcome, q=q).items() if v}
    return {"items": [summary(d) for d in await svc().store.list_conv(flt)]}


@app.get("/api/ops/conversations/{cid}")
async def ops_detail(cid: str, _=Depends(ops_auth)):
    d = await svc().store.get_conv(cid)
    if not d:
        raise HTTPException(404, "conversation not found")
    msgs, evts = await svc().store.messages(cid), await svc().store.events(cid)
    return {**summary(d), "slots": d["conv"]["slots"], "intent": d["conv"]["intent"],
            "messages": [{"role": m["role"], "text": m["text"], "at": iso(m["at"])} for m in msgs],
            "timeline": [{"at": iso(e["at"]), "event": e["event"], "detail": e["detail"]} for e in evts]}


@app.get("/api/ops/shipments/{awb}/timeline")
async def ops_timeline(awb: str, _=Depends(ops_auth)):
    return {"awb": awb, "timeline": [{"at": iso(e["at"]), "event": e["event"], "detail": e["detail"]}
                                     for e in await svc().store.events_by_awb(awb)]}


@app.post("/api/ops/conversations/{cid}/takeover")
async def ops_takeover(cid: str, who=Depends(ops_auth)):
    await guarded(svc().takeover(cid, who))
    return {"ok": True}


@app.post("/api/ops/conversations/{cid}/reply")
async def ops_reply(cid: str, b: MsgBody, who=Depends(ops_auth)):
    await guarded(svc().human_reply(cid, b.text, who))
    return {"ok": True}


@app.post("/api/ops/conversations/{cid}/release")
async def ops_release(cid: str, _=Depends(ops_auth)):
    await guarded(svc().release(cid))
    return {"ok": True}


@app.get("/api/ops/metrics")
async def ops_metrics(_=Depends(ops_auth)):
    return await svc().metrics()


@app.post("/api/ops/sync")
async def ops_sync(limit: int = 20, _=Depends(ops_auth)):
    """Pull open NDRs from the TMS and start conversations (polling instead of a webhook)."""
    started = await svc().poll_new(limit)
    return {"started": started}


# built frontend (added later), served from the same URL
dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
