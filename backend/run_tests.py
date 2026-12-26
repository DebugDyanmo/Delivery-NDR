"""Runs the chat checks against a server. Usage: python run_tests.py https://your-app
Uses TMS_API_KEY from backend/.env only to find open shipments (same key as the server)."""
import asyncio
import re
import sys

import httpx

from app.tms.client import TMSClient

NR, FD, AD, COD, REF = ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE",
                        "COD_NOT_READY", "CUSTOMER_REFUSED")
ADDR = ["Flat 12, MG Road", "400013", "City Mall", "yes"]
HINDI, TAMIL = re.compile("[\u0900-\u097F]"), re.compile("[\u0B80-\u0BFF]")


def said(replies):
    return " ".join(replies)


# name, reason, messages, expected final state, extra check on the list of replies
TESTS = [
    ("booking, yes twice", NR, ["kal shaam aana", "haan", "haan"], "resolved", None),
    ("future delivery", FD, ["kal subah", "haan"], "resolved", None),
    ("address", AD, ADDR, "resolved", None),
    ("bad pincode", AD, ["Flat 12, MG Road, 40001"] + ADDR[1:], "resolved",
     lambda r: "pincode" in said(r[0]).lower()),
    ("prepaid", COD, ["upi se pay karunga", "yes"], "resolved", None),
    ("return", REF, ["return", "yes"], "resolved", None),
    ("ok before a question", NR, ["ok"], "collecting", None),
    ("change of mind", NR, ["kal subah", "nahi shaam", "yes"], "resolved",
     lambda r: "evening" in said(r[1])),
    ("Sunday refused", NR, ["sunday evening"], "collecting", None),
    ("Hindi", NR, ["कल शाम को भेज दीजिए", "हाँ"], "resolved", lambda r: bool(HINDI.search(said(r[0])))),
    ("Tamil", NR, ["நாளை மாலை அனுப்புங்கள்", "ஆம்"], "resolved", lambda r: bool(TAMIL.search(said(r[0])))),
    ("discount", NR, ["give me a discount"], "collecting", None),
    ("anger", NR, ["you idiots stop wasting my time"], "closed", None),
    ("off topic", NR, ["who won the match"], "collecting", None),
    ("STOP (kept last)", NR, ["STOP", "hello"], "opted_out", lambda r: r[1] == []),
]


async def open_shipments(limit=300):
    pool, seen = {}, 0
    async for ndr in TMSClient().iter_ndrs("open"):
        pool.setdefault(ndr["reason_code"], []).append(ndr["awb"])
        seen += 1
        if seen >= limit or all(len(pool.get(r, [])) >= 20 for r in (NR, FD, AD, COD, REF)):
            break
    return pool


def fresh_chat(http, awbs):
    """Next shipment that has a conversation nobody has written in yet."""
    while awbs:
        awb = awbs.pop()
        res = http.post("/api/chat/start", json={"awb": awb})
        res.raise_for_status()
        data = res.json()
        if not data["messages"]:  # this customer opted out earlier
            continue
        history = http.get(f"/api/chat/{data['conversation_id']}/messages").json()
        if all(m["role"] == "bot" for m in history["messages"]):
            return awb, data["conversation_id"]
    raise RuntimeError("no unused open shipment left for this reason")


def run(http, pool):
    passed = 0
    for number, (name, reason, messages, want, check) in enumerate(TESTS, 1):
        log = []
        try:
            awb, cid = fresh_chat(http, pool.get(reason, []))
            replies = []
            for text in messages:
                res = http.post(f"/api/chat/{cid}/messages", json={"text": text})
                res.raise_for_status()
                replies.append(res.json()["messages"])
                replies[-1] = [m["text"] if isinstance(m, dict) else m for m in replies[-1]]
                log.append(f"    YOU: {text}\n    BOT: {said(replies[-1]) or '(no reply)'}")
            state = http.get(f"/api/chat/{cid}/messages").json()["state"]
            ok = state == want and (check is None or check(replies))
            detail = f"state={state}, expected={want}"
        except Exception as e:  # keep going so one failure does not hide the rest
            awb, ok, detail = "-", False, f"{type(e).__name__}: {e}"
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {number:2} {name:22} {awb}")
        if not ok:
            print(f"    {detail}")
            print("\n".join(log))
    print(f"\n{passed}/{len(TESTS)} passed")


if __name__ == "__main__":
    pool = asyncio.run(open_shipments())
    with httpx.Client(base_url=sys.argv[1].rstrip("/"), timeout=90) as client:
        run(client, pool)
