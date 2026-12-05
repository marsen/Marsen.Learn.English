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


def test_accept_script_records_the_current_prompt_fingerprint(tmp_path):
    """指示改過、稿子手改後 accept：記下現在的指示指紋，稿子不再因「prompt 已改」過期。"""
    from src.core.meta import accept, check_chain, prompt_hash
    from tests.test_run import stamped_fixture
    from src.core.meta import load_meta, read_set
    d = stamped_fixture(tmp_path)
    meta, set_ = load_meta(d), read_set(d)
    meta["stages"]["script"]["prompt"] = "old-prompt"
    assert any(o["stage"] == "script" and "prompt 已改" in o["reason"] for o in check_chain(meta, set_, None))
    accept(meta, set_, "script", "手改開場")
    assert meta["stages"]["script"]["prompt"] == prompt_hash("script", 1)
    assert next(o for o in check_chain(meta, set_, None) if o["stage"] == "script")["state"] == "ok"


def test_accept_clears_the_redo_mark_of_that_stage(tmp_path):
    """#297：--force 重做後沒等新回覆、改成手改 accept，重做標記要清掉，之後換掉驗證沒過的稿子照常算重寫。"""
    from src.core.meta import accept, load_meta, read_set
    from tests.test_run import stamped_fixture
    d = stamped_fixture(tmp_path)
    meta, set_ = load_meta(d), read_set(d)
    meta["redo"] = {"script": True, "plan": True}
    accept(meta, set_, "script", "手改開場")
    assert meta["redo"] == {"plan": True}
    accept(meta, set_, "plan", "手改")
    assert "redo" not in meta
