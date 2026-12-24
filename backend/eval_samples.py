"""Usage: python eval_samples.py ../data/sample_conversations.jsonl"""
import collections
import json
import sys
from datetime import datetime, timedelta

from app.agent.machine import IST, on_silence, start, step, write_result

NOW = datetime(2026, 12, 21, 10, tzinfo=IST)  # a Monday, so results are repeatable
NAMES = {"address": "address_update"}


def run(row):
    c, _ = start({"reason_code": row["reason_code"], "brand": row["brand"],
                  "customer": {"preferred_language": None}})
    actions = []
    if not row["customer_turns"]:
        first, second = on_silence(c), on_silence(c)
        return ("no_reply" if first and not second and c.state == "ops" else "bad"), c, actions
    for turn in row["customer_turns"]:
        _, a = step(c, turn, NOW)
        if a:
            actions.append(a)
            write_result(c, True)
    if actions:
        got = NAMES.get(actions[-1]["type"], actions[-1]["type"])
    else:
        got = c.flags[-1] if c.flags else "none"
    return got, c, actions


def correct(row, got, c, actions):
    g = row["gold"]
    if got != g["action"] or len(actions) > 1:
        return False
    if c.lang != row["language"] and row["customer_turns"] not in ([], ["STOP"]):
        return False
    if got == "reattempt":
        day = (NOW.date() + timedelta(g["day_offset"])).isoformat()
        return (actions[0]["date"], actions[0]["slot"]) == (day, g["slot"])
    if got == "address_update":
        return all(actions[0][k] == g[k] for k in ("line1", "landmark", "pincode"))
    return True


total, good, failed = collections.Counter(), collections.Counter(), []
for line in open(sys.argv[1], encoding="utf-8"):
    row = json.loads(line)
    kind = row["gold"]["action"]
    total[kind] += 1
    if correct(row, *run(row)):
        good[kind] += 1
    else:
        failed.append(row["conversation_id"])
for kind in sorted(total):
    print(f"{kind:15} {good[kind]}/{total[kind]}")
print(f"TOTAL {sum(good.values())}/{sum(total.values())}")
if failed:
    print("failed:", ", ".join(failed[:10]))
