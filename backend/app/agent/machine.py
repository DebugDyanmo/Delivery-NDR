"""Conversation state machine. Pure Python: no database, network or LLM.

states: collecting -> confirming -> writing -> resolved
        plus closed, opted_out, ops (handed to the desk), human (taken over)
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.agent import nlu
from app.agent.replies import R, say

IST = ZoneInfo("Asia/Kolkata")
MENU = {"1": "reattempt", "2": "address", "3": "prepaid", "4": "rto"}
SLOT_END = {"morning": 12, "afternoon": 16, "evening": 20}  # assumed hours


@dataclass
class Conversation:
    reason: str
    brand: str = ""
    amount: int = 0
    lang: str = "en"
    state: str = "collecting"
    intent: str | None = None
    slots: dict = field(default_factory=dict)
    seq: int = 0            # change number: keeps A -> B -> A from reusing A's key
    reminded: bool = False
    misses: int = 0         # messages in a row that were not understood
    landmark_asked: bool = False
    menu: bool = True       # the numbered menu was the last thing shown
    action: dict | None = None
    seen: list = field(default_factory=list)  # message ids already handled
    flags: list = field(default_factory=list)
    pin_fails: int = 0      # wrong pincodes in a row


def start(ndr: dict) -> tuple[Conversation, list[str]]:
    lang = (ndr.get("customer") or {}).get("preferred_language") or "en"
    c = Conversation(reason=ndr["reason_code"], brand=ndr.get("brand", ""),
                     amount=ndr.get("cod_amount", 0), lang=lang)
    opening = f"open_{c.reason}" if f"open_{c.reason}" in R else "open_OTHER"
    question = say(opening, c.lang, brand=c.brand, amount=c.amount)
    text = say("hello", c.lang) + " " + question[0].upper() + question[1:]
    return c, [text + "\n\n" + say("menu", c.lang)]


def _pretty(iso: str) -> str:  # FIX5
    return date.fromisoformat(iso).strftime("%a %d %b")


def _done(c: Conversation) -> str:
    """Say exactly what was written to the courier system."""
    a = c.action or {}
    kind = a.get("type")
    if kind == "reattempt":
        slot = say(f"slot_{a['slot']}", c.lang)
        return say("done_reattempt", c.lang, date=_pretty(a["date"]), slot=slot)
    if kind == "address":
        return say("done_address", c.lang, line1=a["line1"], pincode=a["pincode"])
    if kind in ("prepaid", "rto"):
        return say(f"done_{kind}", c.lang)
    return say("done", c.lang)


def allowed_dates(now: datetime) -> list[date]:
    days = [now.date() + timedelta(d) for d in range(4)]
    return [d for d in days if d.weekday() != 6 and not (d == now.date() and now.hour >= 20)]


def _detect_intent(c: Conversation, t: str, raw: str, today: date) -> str | None:
    when = nlu.day_offset(t, today) is not None or nlu.slot(t) or nlu.has_time(t)
    rto = nlu.has(t, nlu.RTO) or (not when and nlu.has(t, nlu.SOFT_RTO))
    if rto and not nlu.has(t, nlu.NOT_RTO):
        return "rto"
    addr = nlu.parse_address(raw)
    if "line1" in addr or ("pincode" in addr and c.reason == "ADDRESS_ISSUE") or \
       (c.intent == "address" and addr) or nlu.has(t, nlu.ADDRESS):
        return "address"
    if nlu.has(t, nlu.PREPAID):
        return "prepaid"
    if when or nlu.has(t, nlu.DELIVER):
        return "reattempt"
    return None


def _collect(c, intent, t, raw, now, pin_ok) -> str:
    """Store new details, then either ask for what is missing or confirm."""
    if intent != c.intent:
        c.intent, c.slots, c.landmark_asked = intent, {}, False
    c.state = "collecting"
    s = c.slots

    if intent == "reattempt":
        off, sl = nlu.day_offset(t, now.date()), nlu.slot(t)
        if off is not None:
            s["date"] = (now.date() + timedelta(off)).isoformat()
        if sl:
            s["slot"] = sl
        valid = [d.isoformat() for d in allowed_dates(now)]
        d = s.get("date")
        passed = d == now.date().isoformat() and "slot" in s and now.hour >= SLOT_END[s["slot"]]
        if d and (d not in valid or passed):
            del s["date"]
            return say("bad_date", c.lang, dates=", ".join(_pretty(v) for v in valid))
        if "date" not in s:
            return say("ask_day", c.lang)
        if "slot" not in s:
            return say("ask_slot", c.lang)

    elif intent == "address":
        new = nlu.parse_address(raw)
        if c.landmark_asked and not new and raw.strip():
            answer = nlu.yes_no(t) if len(nlu.tokens(t)) <= 3 else None
            if answer == "yes":  # "yes" is not a landmark
                return say("ask_landmark", c.lang)
            new = {"landmark": "-" if answer == "no" or nlu.is_none(t) else raw.strip()}
        pin = new.pop("pincode", None)
        s.update(new)
        if pin:
            if len(pin) == 6 and pin_ok(pin):
                s["pincode"] = pin
                c.pin_fails = 0
            else:
                s.pop("pincode", None)
                c.pin_fails += 1
                if c.pin_fails >= 3:  # stop looping: a person takes over
                    c.state = "ops"
                    return say("handoff", c.lang)
                return say("bad_pincode", c.lang)
        if "line1" not in s:
            return say("ask_line1", c.lang)
        if "pincode" not in s:
            return say("ask_pincode", c.lang)
        if "landmark" not in s:
            if not c.landmark_asked:
                c.landmark_asked = True
                return say("ask_landmark", c.lang)
            s["landmark"] = "-"

    c.state = "confirming"
    shown = dict(s)
    if "date" in shown:
        shown["date"] = _pretty(shown["date"])
    if intent == "rto" and nlu.has(t, nlu.MAYBE):
        return say("ask_rto", c.lang)
    return say(f"confirm_{intent}", c.lang, **shown)


def step(c: Conversation, text: str, now: datetime | None = None,
         pin_ok=lambda pin: True, msg_id: str | None = None) -> tuple[list[str], dict | None]:
    """One customer message in; replies and at most one TMS action out."""
    if msg_id:
        if msg_id in c.seen:  # the same message delivered twice
            return [], None
        c.seen.append(msg_id)
    now = (now or datetime.now(IST)).astimezone(IST)
    raw = nlu.PHONE.sub(" ", text).strip()  # FIX2: never parse or keep phone numbers
    t = nlu.fix_typos(raw.lower())
    if c.state in ("opted_out", "human"):
        return [], None
    c.lang = nlu.detect_lang(raw) or c.lang

    if nlu.is_stop(t):  # legal: always first, no confirmation
        c.state, c.seq = "opted_out", c.seq + 1
        c.action = {"type": "opt_out", "seq": c.seq}
        return [say("opted_out", c.lang)], c.action
    if nlu.has(t, nlu.ABUSE):
        c.state = "closed"
        c.flags.append("close_politely")
        return [say("close_abuse", c.lang)], None
    if c.state == "writing":  # a second "yes" while writing does nothing
        return [say("pending", c.lang)], None
    if nlu.has(t, nlu.PROMISE):
        c.flags.append("no_promise")
        return [say("no_promise", c.lang)], None
    if nlu.has(t, nlu.OFF_TOPIC) and not (nlu.slot(t) or nlu.has(t, nlu.DELIVER)):
        c.flags.append("redirect")
        return [say("redirect", c.lang)], None

    if nlu.is_greeting(t):
        if c.state == "confirming":  # greet, then repeat the open question
            shown = dict(c.slots)
            if "date" in shown:
                shown["date"] = _pretty(shown["date"])
            return [say("hello", c.lang) + " " + say(f"confirm_{c.intent}", c.lang, **shown)], None
        c.menu = True
        return [say("help", c.lang) + "\n\n" + say("menu", c.lang)], None

    # A number picks from the menu, only while the menu is on screen.
    choice = t.strip(" .)") if c.menu else ""
    if choice in MENU:
        c.misses, c.intent, c.menu = 0, None, False
        return [_collect(c, MENU[choice], "", "", now, pin_ok)], None
    if choice == "5":
        c.state = "ops"
        return [say("handoff", c.lang)], None

    if len(nlu.tokens(t)) <= 5 and nlu.has(t, nlu.WAIT):
        return [say("wait", c.lang)], None
    if nlu.has(t, nlu.WHO):
        c.menu = True
        return [say("who", c.lang, brand=c.brand) + "\n\n" + say("menu", c.lang)], None
    if nlu.has(t, nlu.COMPLAINT) and not nlu.has(t, nlu.RTO):
        c.state, c.menu = "ops", True
        return [say("complaint", c.lang)], None

    if nlu.has(t, nlu.HUMAN):
        c.state, c.menu = "ops", True
        return [say("handoff", c.lang)], None

    intent = _detect_intent(c, t, raw, now.date())
    answer = nlu.yes_no(t)
    # "yes, but make it evening" is a change, not a confirmation
    changed = nlu.slot(t) or nlu.day_offset(t, now.date()) is not None or nlu.PIN.search(t)

    if c.state == "confirming" and not changed:
        if answer == "yes" and intent in (None, c.intent):
            c.state, c.seq = "writing", c.seq + 1
            c.action = {"type": c.intent, "seq": c.seq, **c.slots}
            return [], c.action
        if answer == "no" and intent is None:
            c.state, c.slots, c.landmark_asked = "collecting", {}, False
            return [say("clarify", c.lang)], None

    when = ["when", "kab", "eta", "कब", "எப்போது", "how long", "kitne din", "कितने दिन"]
    if c.state == "resolved" and intent is None and nlu.has(t, when):
        c.misses, c.menu = 0, True  # "5" now means: talk to the team
        if (c.action or {}).get("type") == "reattempt":
            return [_done(c)], None  # we do know this date
        return [say("no_eta", c.lang)], None
    thanks = ["bye", "goodbye", "great", "cool", "thanks", "thank you", "shukriya", "dhanyavad", "धन्यवाद", "शुक्रिया", "நன்றி"]
    if c.state == "resolved" and intent is None and (nlu.has(t, thanks) or answer == "no"):
        c.misses = 0
        return [say("welcome", c.lang)], None
    if c.state == "ops" and intent is None and (answer == "yes" or nlu.has(t, thanks)):
        return [say("queued", c.lang)], None  # "ok" after a handoff is not a miss
    if c.state == "resolved" and intent is None and answer == "yes":
        return [_done(c)], None  # repeated "yes": no second write
    if intent is None and c.intent and c.state == "collecting":
        intent = c.intent  # a bare "evening" or landmark answers our question
    if intent is None:  # ask once, then hand to a person instead of looping
        c.misses += 1
        c.menu = True
        if c.misses == 1:
            return [say("already_done" if c.state == "resolved" else "clarify", c.lang)], None
        c.state = "ops"
        return [say("handoff" if c.misses == 2 else "queued", c.lang)], None
    c.misses, c.menu = 0, False
    return [_collect(c, intent, t, raw, now, pin_ok)], None


def write_result(c: Conversation, ok: bool) -> list[str]:
    """Call after the TMS write. ok=False means the outcome is still unknown."""
    if c.state in ("opted_out", "human"):  # a person took over: stay quiet
        return []
    if not ok:
        return [say("pending", c.lang)]
    c.state = "resolved"
    return [_done(c)]


def on_silence(c: Conversation) -> list[str]:
    """Called by the reminder worker when the customer has not replied."""
    if c.state not in ("collecting", "confirming"):
        return []
    if not c.reminded:
        c.reminded = True
        return [say("reminder", c.lang, brand=c.brand)]
    c.state = "ops"
    return []


def write_rejected(c: Conversation, code: str) -> list[str]:
    """Call when the TMS refuses a write (4xx). `code` is error.code from the TMS."""
    if c.state in ("opted_out", "human"):
        return []
    if code in ("SUNDAY", "BAD_DATE"):
        c.state = "collecting"
        c.slots.pop("date", None)
        days = ", ".join(_pretty(d.isoformat()) for d in allowed_dates(datetime.now(IST)))
        return [say("bad_date", c.lang, dates=days)]
    if code == "BAD_PINCODE":
        c.state = "collecting"
        c.slots.pop("pincode", None)
        return [say("bad_pincode", c.lang)]
    c.state = "ops"  # anything else: a person decides
    return [say("handoff", c.lang)]
