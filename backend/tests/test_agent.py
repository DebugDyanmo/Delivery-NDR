from datetime import datetime

from app.agent.machine import IST, on_silence, start, step, write_result

MON = datetime(2026, 12, 21, 10, tzinfo=IST)
FRI = datetime(2026, 12, 25, 10, tzinfo=IST)


def conv(reason="CUSTOMER_NOT_REACHABLE", lang=None):
    return start({"reason_code": reason, "brand": "Plum", "cod_amount": 499,
                  "customer": {"preferred_language": lang}})[0]


def run(c, *msgs, now=MON, **kw):
    return [a for a in (step(c, m, now, **kw)[1] for m in msgs) if a]


def test_confirm_before_write_and_single_write():
    c = conv()
    assert run(c, "tomorrow evening") == []
    assert run(c, "yes", "yes", "ok")[0]["date"] == "2026-12-22"
    assert c.seq == 1


def test_stop_versus_anger():
    assert run(conv(), "STOP")[0]["type"] == "opt_out"
    angry = conv()
    assert run(angry, "You idiots, stop wasting my time") == []
    assert angry.state == "closed"


def test_silent_after_opt_out_and_takeover():
    c = conv()
    run(c, "STOP")
    assert step(c, "tomorrow", MON) == ([], None)
    h = conv()
    h.state = "human"
    assert step(h, "tomorrow", MON) == ([], None)


def test_sunday_is_refused():
    c = conv()
    replies, action = step(c, "day after tomorrow evening", FRI)
    assert action is None and "Sat 26 Dec" in replies[0] and c.state == "collecting"
    assert run(c, "tomorrow", "yes", now=FRI)[0]["slot"] == "evening"


def test_change_of_mind_reconfirms():
    c = conv()
    action = run(c, "tomorrow morning", "yes but make it evening", "yes")
    assert len(action) == 1 and action[0]["slot"] == "evening"


def test_unserviceable_pincode_and_landmark_once():
    c = conv("ADDRESS_ISSUE")
    ok = lambda p: p != "999999"
    assert run(c, "Flat 3, MG Road, 999999", pin_ok=ok) == []
    assert "pincode" not in c.slots and c.slots["line1"] == "Flat 3, MG Road"
    action = run(c, "400013", "City Mall", "yes", pin_ok=ok)[0]
    assert (action["pincode"], action["landmark"]) == ("400013", "City Mall")


def test_yes_out_of_nowhere_writes_nothing():
    assert run(conv(), "yes", "ok") == []


def test_unknown_write_is_not_reported_as_done():
    c = conv()
    run(c, "tomorrow evening", "yes")
    write_result(c, ok=False)
    assert c.state == "writing" and run(c, "yes") == []


def test_one_reminder_then_ops():
    c = conv()
    assert len(on_silence(c)) == 1
    assert on_silence(c) == [] and c.state == "ops"


def test_reply_language():
    c = conv(lang="ta")
    assert c.lang == "ta"
    step(c, "kal shaam ko bhej do", MON)
    assert c.lang == "hinglish"


def test_wanting_delivery_never_confirms_a_return():
    c = conv("CUSTOMER_REFUSED")
    assert run(c, "nahi chahiye ab", "haan chahiye") == []
    assert c.intent == "reattempt"


def test_off_topic_word_does_not_hide_a_request():
    c = conv()
    run(c, "I was at a movie, come tomorrow evening")
    assert c.state == "confirming"


THU = datetime(2026, 12, 24, 10, tzinfo=IST)


def test_stop_in_other_words():
    for m in ["please don't send me messages anymore", "stop sending me texts", "no more messages"]:
        assert run(conv(), m)[0]["type"] == "opt_out", m


def test_clock_times_and_dates_are_not_addresses():
    c = conv()
    step(c, "5 baje aana", THU)
    assert (c.intent, c.slots["slot"], c.lang) == ("reattempt", "evening", "hinglish")
    d = conv()
    replies, action = step(d, "28th ko bhejo", THU)
    assert d.intent == "reattempt" and action is None and "Sat 26 Dec" in replies[0]
    e = conv()
    step(e, "saturday 10 am", THU)
    assert (e.slots["date"], e.slots["slot"]) == ("2026-12-26", "morning")


def test_ordinals_inside_addresses():
    c = conv("ADDRESS_ISSUE")
    step(c, "Flat 2, 4th floor, 1st Main Road, 560001", THU)
    assert c.intent == "address" and c.slots["pincode"] == "560001"


def test_gpay_and_dont_need():
    a, b = conv(), conv()
    step(a, "I'll pay by gpay", THU)
    step(b, "I don't need it now", THU)
    assert (a.intent, b.intent) == ("prepaid", "rto")


def test_yes_is_not_a_landmark():
    c = conv("ADDRESS_ISSUE")
    run(c, "Flat 3, MG Road, 400013", "yes")
    assert "landmark" not in c.slots and c.state == "collecting"


def test_corrected_pincode_in_one_message():
    c = conv("ADDRESS_ISSUE")
    run(c, "Flat 3, MG Road, 40001 sorry 400013")
    assert c.slots["pincode"] == "400013"


def test_same_message_twice():
    c = conv()
    step(c, "tomorrow evening", MON, msg_id="m1")
    assert step(c, "tomorrow evening", MON, msg_id="m1") == ([], None)


def test_human_takeover_during_write_stays_quiet():
    c = conv()
    run(c, "tomorrow evening", "yes")
    c.state = "human"
    assert write_result(c, True) == []


def test_key_changes_with_change_number():
    from app.tms.client import idempotency_key
    k = lambda seq: idempotency_key("a", "n", "reattempt", {"d": 1}, seq)
    assert k(1) == k(1) and k(1) != k(3)


def test_small_typos_and_haa():
    c = conv()
    action = run(c, "tomorow dophar", "haa")[0]
    assert (action["date"], action["slot"]) == ("2026-12-22", "afternoon")


def test_two_misses_hand_over_to_a_person():
    c = conv()
    run(c, "asdf qwer")
    replies, _ = step(c, "zxcv", MON)
    assert c.state == "ops" and replies
    assert step(c, "poiu", MON)[0]  # never a silent dead end


def test_plain_return():
    c = conv("CUSTOMER_REFUSED")
    step(c, "return", MON)
    assert (c.intent, c.state) == ("rto", "confirming")


def test_small_talk_after_done_is_not_escalated():
    c = conv()
    run(c, "tomorrow evening", "yes")
    write_result(c, True)
    for m in ["ok thanks", "atleast reply", "nope"]:
        replies, action = step(c, m, MON)
        assert replies and action is None and c.state == "resolved", m


def test_unknown_reason_code_still_starts():
    c, replies = start({"reason_code": "SOMETHING_NEW", "brand": "Plum"})
    assert "Plum" in replies[0] and c.state == "collecting"


def test_menu_number_works_after_a_miss():
    c = conv()
    run(c, "asdf qwer", "4")
    assert (c.intent, c.state) == ("rto", "confirming")
    assert run(c, "yes")[0]["type"] == "rto"


def test_opening_greets_and_offers_a_menu():
    c, replies = start({"reason_code": "CUSTOMER_REFUSED", "brand": "Plum"})
    assert replies[0].startswith("Hi! Your Plum order") and "5 Talk to our team" in replies[0]
    assert step(c, "4", MON)[0] and c.intent == "rto"


def test_greeting_is_not_a_miss():
    c = conv()
    for m in ["hello", "good evening", "namaste"]:
        replies, action = step(c, m, MON)
        assert replies and action is None and c.misses == 0 and c.intent is None, m


def test_wait_complaint_and_who():
    c = conv("ADDRESS_ISSUE")
    step(c, "address", MON)
    replies, _ = step(c, "wait", MON)
    assert "take your time" in replies[0] and c.intent == "address"
    d = conv()
    replies, action = step(d, "accha nahi aaya hai product", MON)
    assert d.state == "ops" and action is None
    assert step(d, "4", MON)[0] and d.intent == "rto"
    assert "OTP" in step(conv(), "who are you", MON)[0][0]


def test_hi_asks_how_to_help():
    assert step(conv(), "hi", MON)[0][0].startswith("Hi! How may I help you today?")


def test_done_says_what_happened():
    c = conv()
    run(c, "monday evening", "yes", now=FRI)
    assert write_result(c, True) == ["Done. Delivery scheduled for Mon 28 Dec, evening."]
    assert step(c, "yes", FRI)[0] == ["Done. Delivery scheduled for Mon 28 Dec, evening."]


def test_hypothetical_return_is_asked_not_assumed():
    c = conv()
    replies, action = step(c, "What if I need to cancel", MON)
    assert action is None and replies[0].startswith("Do you want to return it?")
