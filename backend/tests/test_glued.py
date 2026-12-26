from datetime import datetime

from app.agent.machine import IST, start, step


def test_payonline_without_space_is_understood():
    c, _ = start({"reason_code": "CUSTOMER_NOT_REACHABLE", "brand": "Plum", "cod_amount": 1,
                  "customer": {"preferred_language": None}})
    replies, action = step(c, "payonline", datetime(2026, 12, 26, 12, tzinfo=IST))
    assert c.intent == "prepaid" and action is None and "online payment" in replies[0].lower()
