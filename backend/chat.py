"""Terminal chat for manual testing. Usage (run from the backend folder):
    python chat.py https://your-service.onrender.com [AWB]
Not part of the product; do not commit it."""
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")
URL = sys.argv[1].rstrip("/")
TMS = "https://d2fx6o52qv8n2b.cloudfront.net"
REASONS = [
    ("Customer not reachable", "CUSTOMER_NOT_REACHABLE"),
    ("Address issue", "ADDRESS_ISSUE"),
    ("Future delivery requested", "FUTURE_DELIVERY_REQUESTED"),
    ("Customer refused", "CUSTOMER_REFUSED"),
    ("Cash not ready (COD)", "COD_NOT_READY"),
]
key = [l.split("=", 1)[1].strip() for l in open(".env") if l.startswith("TMS_API_KEY=")][0]


def find_awb(o):
    if isinstance(o, dict):
        if "awb" in o:
            return o["awb"]
        o = list(o.values())
    if isinstance(o, list):
        for v in o:
            found = find_awb(v)
            if found:
                return found


awb = sys.argv[2] if len(sys.argv) > 2 else None
if not awb:
    for i, (label, _) in enumerate(REASONS, 1):
        print(f"{i}. {label}")
    print("6. Use an existing shipment (type its AWB)")
    print("7. Other: type your own reason")
    pick = input("Choose 1-7 (Enter = 1): ").strip() or "1"
    if pick == "6":
        awb = input("AWB: ").strip()
    else:
        if pick == "7":
            reason = input("Reason code: ").strip().upper().replace(" ", "_")
        else:
            reason = REASONS[int(pick) - 1][1]
        r = httpx.post(TMS + "/v1/sandbox/ndr", headers={"Authorization": "Bearer " + key},
                       json={"reason_code": reason, "language": "en", "customer_name": "Test User"},
                       timeout=60)
        print("new test shipment:", r.status_code)
        if r.status_code >= 400:
            sys.exit("TMS said: " + r.text[:300])
        awb = find_awb(r.json())
        if not awb:
            sys.exit("could not read the AWB from: " + r.text[:300])
print("AWB:", awb)

r = httpx.post(URL + "/api/eval/conversations", json={"awb": awb, "tms_api_key": key}, timeout=120)
if r.status_code != 200:
    sys.exit(f"start failed: {r.status_code} {r.text}")
cid = r.json()["conversation_id"]
for m in r.json()["messages"]:
    print("BOT:", m["text"])

while True:
    text = input("YOU: ").strip()
    if text in ("/quit", "/q"):
        break
    r = httpx.post(f"{URL}/api/eval/conversations/{cid}/messages", json={"text": text}, timeout=120)
    if r.status_code != 200:
        print("error:", r.status_code, r.text)
        continue
    for m in r.json()["messages"] or [{"text": "(no reply)"}]:
        print("BOT:", m["text"])
