from app.agent import nlu


def test_ji_and_friends_are_yes():
    for t in ["ji", "Ji", "जी", "haan ji", "bilkul", "thik hai"]:
        assert nlu.yes_no(t.lower()) == "yes", t


def test_no_still_wins():
    assert nlu.yes_no("ji nahi") == "no"
    assert nlu.yes_no("जी नहीं") == "no"
