from datetime import datetime

from app.agent import nlu
from app.agent.machine import IST, start, step

NOW = datetime(2026, 12, 26, 23, 38, tzinfo=IST)


def chat():
    c, _ = start({"reason_code": "CUSTOMER_NOT_REACHABLE", "brand": "B", "cod_amount": 1,
                  "customer": {"preferred_language": None}})
    return c


def test_date_and_time_range_is_a_booking_not_an_address():
    c = chat()
    step(c, "1", NOW)
    replies, _ = step(c, "i want it to be monday december 28 between 3 to5 pm", NOW)
    assert c.intent == "reattempt"
    assert "Mon 28 Dec" in replies[0] and "afternoon" in replies[0]


def test_month_first_dates_and_ranges():
    today = NOW.date()
    assert nlu.day_offset("december 28", today) == 2
    assert nlu.slot("between 3 to5 pm") == "afternoon"
    assert nlu.slot("9 to 11 am") == "morning"
    assert nlu.slot("6-8 pm") == "evening"


def test_real_addresses_are_still_addresses():
    for text in ["Flat 3-B, Green Park, 110016", "12-14 Park Street, near City Mall", "H.No 5, Sector 21"]:
        assert nlu.parse_address(text).get("line1"), text
