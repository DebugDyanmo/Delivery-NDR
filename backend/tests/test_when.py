from datetime import datetime

from app.agent.machine import IST, start, step, write_result

NOW = datetime(2026, 12, 26, 12, tzinfo=IST)


def chat(reason, lang=None):
    c, _ = start({"reason_code": reason, "brand": "B", "cod_amount": 1,
                  "customer": {"preferred_language": lang}})
    return c


def finish(c, msgs):
    for m in msgs:
        _, action = step(c, m, NOW)
        if action:
            write_result(c, True)


def test_when_after_a_return_says_no_exact_date_and_offers_the_team():
    c = chat("CUSTOMER_REFUSED")
    finish(c, ["4", "yes"])
    replies, action = step(c, "by when?", NOW)
    assert action is None and "exact date" in replies[0] and "5" in replies[0]
    step(c, "5", NOW)
    assert c.state == "ops"


def test_when_after_a_booking_repeats_the_date():
    c = chat("CUSTOMER_NOT_REACHABLE")
    finish(c, ["1", "monday evening", "yes"])
    replies, action = step(c, "when will it come?", NOW)
    assert action is None and "Mon 28 Dec" in replies[0]


def test_hinglish_kab():
    c = chat("CUSTOMER_REFUSED", "hinglish")
    finish(c, ["4", "haan"])
    replies, _ = step(c, "kab tak?", NOW)
    assert "exact date" in replies[0] or "exact date nahi" in replies[0]
