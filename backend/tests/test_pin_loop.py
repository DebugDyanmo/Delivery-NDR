from datetime import datetime

from app.agent.machine import IST, start, step

NOW = datetime(2026, 12, 26, 12, tzinfo=IST)


def test_three_wrong_pincodes_hand_over_to_ops():
    c, _ = start({"reason_code": "ADDRESS_ISSUE", "brand": "Plum", "cod_amount": 1,
                  "customer": {"preferred_language": None}})
    no = lambda p: False
    step(c, "Flat 3, MG Road, 110256", NOW, pin_ok=no)
    assert c.state != "ops"
    step(c, "131001", NOW, pin_ok=no)
    assert c.state != "ops"
    step(c, "201310", NOW, pin_ok=no)
    assert c.state == "ops"


def test_a_good_pincode_resets_the_count():
    c, _ = start({"reason_code": "ADDRESS_ISSUE", "brand": "Plum", "cod_amount": 1,
                  "customer": {"preferred_language": None}})
    step(c, "Flat 3, MG Road, 110256", NOW, pin_ok=lambda p: False)
    step(c, "131001", NOW, pin_ok=lambda p: False)
    step(c, "400013", NOW, pin_ok=lambda p: True)
    assert c.pin_fails == 0 and c.state != "ops"
