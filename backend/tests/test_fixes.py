from datetime import datetime

from app.agent.machine import IST, on_silence, start, step, write_rejected

THU = datetime(2026, 12, 24, 10, tzinfo=IST)


def conv(reason="CUSTOMER_NOT_REACHABLE"):
    return start({"reason_code": reason, "brand": "Plum", "cod_amount": 499,
                  "customer": {"preferred_language": None}})[0]


def test_new_day_beats_weak_return_words():
    for msg in ["வேண்டாம், நாளை அனுப்புங்கள்", "nahi chahiye aaj, kal bhej do",
                "wapas aa jao kal subah", "Please send it back, I'm travelling. Deliver Monday evening"]:
        c = conv()
        step(c, msg, THU)
        assert c.intent == "reattempt", msg


def test_clear_return_still_works():
    for msg in ["I never ordered this", "cancel it", "nahi chahiye ab"]:
        c = conv()
        step(c, msg, THU)
        assert c.intent == "rto", msg


def test_phone_number_is_not_an_address():
    c = conv()
    step(c, "Call me on 9876543210 tomorrow evening", THU)
    assert c.intent == "reattempt" and c.slots["slot"] == "evening"


def test_none_is_not_a_landmark():
    c = conv("ADDRESS_ISSUE")
    step(c, "Flat 3, MG Road, 400013", THU)
    step(c, "none", THU)
    assert c.slots["landmark"] == "-"


def test_rejected_write_does_not_get_stuck():
    c = conv()
    step(c, "tomorrow evening", THU)
    step(c, "yes", THU)
    assert c.state == "writing"
    replies = write_rejected(c, "SUNDAY")
    assert c.state == "collecting" and "date" not in c.slots and replies
    c2 = conv()
    step(c2, "tomorrow evening", THU)
    step(c2, "yes", THU)
    write_rejected(c2, "SOMETHING_ELSE")
    assert c2.state == "ops"


def test_dates_are_readable():
    c = conv()
    replies, _ = step(c, "tomorrow evening", THU)
    assert "Fri 25 Dec" in replies[0] and "2026-12-25" not in replies[0]


def test_refund_wapas_is_a_refund_not_a_return():
    c = conv()
    replies, action = step(c, "mujhe paisa wapas chahiye", THU)
    assert action is None and "no_promise" in c.flags
