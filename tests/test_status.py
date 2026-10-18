"""進度（status）只回「走到第幾步」：依序走，停在第一個還沒完成的階段之前。"""
from src.core.meta import derive_status


def chain(**states):
    order = ["skeleton", "plan", "script", "paper", "validate", "blind", "ai_review", "speak"]
    return [{"stage": s, "state": states[s]} for s in order if s in states]


def test_stops_at_first_unfinished():
    assert derive_status(chain(skeleton="ok", plan="ok", script="stale", paper="ok")) == "planned"


def test_blind_warned_still_counts_as_passed():
    c = chain(skeleton="ok", plan="ok", script="ok", paper="ok", validate="ok", blind="warned")
    assert derive_status(c) == "blind_passed"


def test_full_run_is_voiced_and_needs_ai_review_before():
    base = dict(skeleton="ok", plan="ok", script="ok", paper="ok", validate="ok", blind="ok")
    assert derive_status(chain(**base, speak="ok")) == "blind_passed"   # 沒審稿就不算走過審稿
    assert derive_status(chain(**base, ai_review="ok")) == "ai_reviewed"
    assert derive_status(chain(**base, ai_review="ok", speak="ok")) == "voiced"
