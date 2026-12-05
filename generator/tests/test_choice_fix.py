"""#302：選擇題被 AI 審稿擋下時，判斷每條意見要改選項（回 plan 重抽）還是稿子（重寫對話）。"""
import json

import pytest

from src.core.events import read_events
from src.errors import ProviderError
from src.steps.choice_fix import QUESTIONS, TRANSCRIPT, build_prompt, locate

from .test_choice import a_set

OPTION = {"question_id": "q10", "category": "ambiguity", "severity": "warn", "message": "unused option C is too close",
          "suggestion": "replace option C"}
TALK = {"question_id": "q02", "category": "ambiguity", "severity": "warn", "message": "B is not ruled out", "suggestion": "rule B out"}
PAPER_WIDE = {"question_id": None, "category": "consistency", "severity": "warn", "message": "the paper says center"}


@pytest.fixture
def choice(tmp_path, monkeypatch):
    """一套選擇題（假的 meta.json 讓 events.jsonl 記得下來）＋假的文字提供者。"""
    sk, plan, script, paper, _, _ = a_set(2)
    d = tmp_path / "s2-x"
    (d / "responses").mkdir(parents=True)
    for name, body in (("skeleton", sk), ("plan", plan), ("script", script), ("paper", paper), ("meta", {"set_id": "s2-x"})):
        (d / f"{name}.json").write_text(json.dumps(body))
    calls = []

    def run(reply, gate=(OPTION, TALK), fail=False):
        def generate(kind, prompt, dir):
            calls.append((kind, prompt))
            if fail:
                raise ProviderError("claude 失敗")
            return {"status": "done", "data": reply, "event": {"usage": {"input_tokens": 1}}}
        monkeypatch.setattr("src.steps.choice_fix.get_text_provider", lambda name, model=None: {"generate": generate})
        lines = []
        located = locate(d, list(gate), {"text": "claude", "model": "m"}, lines.append)
        return located, "\n".join(lines)
    return d, run, calls


def test_prompt_shows_the_paper_with_options_the_key_and_every_problem():
    sk, plan, script, paper, _, _ = a_set(2)
    prompt = build_prompt([OPTION, TALK, PAPER_WIDE], plan, script, paper)
    assert "first 1" in prompt and "feature G" in prompt                     # 題目卷畫出選項
    assert "q01: answer='B' ('second 1')" in prompt                          # 字母和選項文字
    assert "Here is the clue for number 1." in prompt                        # 逐字稿
    assert "1. q10 [ambiguity]: unused option C is too close Suggestion: replace option C" in prompt
    assert "3. whole test [consistency]: the paper says center" in prompt
    assert "{{" not in prompt


def test_each_problem_goes_to_the_side_the_ai_names_with_its_reason(choice):
    d, run, calls = choice
    located, text = run({"fixes": [{"problem": 1, "fix_in": "questions", "reason": "C overlaps"},
                                   {"problem": 2, "fix_in": "transcript", "reason": "say B is wrong"}]})
    assert [(x["finding"], x["fix_in"], x["reason"]) for x in located] == [(OPTION, QUESTIONS, "C overlaps"), (TALK, TRANSCRIPT, "say B is wrong")]
    assert "q10 問題在選項" in text and "q02 問題在稿子" in text
    assert [k for k, _ in calls] == ["choice_fix"]
    assert (d / "prompts" / "choice_fix.md").exists()


@pytest.mark.parametrize("reply", [
    {"fixes": [{"problem": 1, "fix_in": "maybe"}]}, {"fixes": [{"problem": 1}]}, {"fixes": []}, {"oops": 1}, [], None,
    {"fixes": [{"problem": [1], "fix_in": "questions"}]}, {"fixes": [{"problem": {"n": 1}, "fix_in": "questions"}]},   # 題號不是整數（review 建議 1）
    {"fixes": [{"problem": "1", "fix_in": "questions"}]}, {"fixes": [{"problem": True, "fix_in": "questions"}]},
])
def test_anything_doubtful_counts_as_a_transcript_problem(choice, reply):
    _, run, _ = choice
    located, _ = run(reply, gate=[OPTION])
    assert [x["fix_in"] for x in located] == [TRANSCRIPT]


def test_the_call_is_logged_with_its_usage(choice):
    d, run, _ = choice
    run({"fixes": [{"problem": 1, "fix_in": "questions"}]}, gate=[OPTION])
    (e,) = [e for e in read_events(d) if e["step"] == "generate"]
    assert e["kind"] == "choice_fix" and e["code"] == 0 and e["usage"] == {"input_tokens": 1} and e["model"] == "m" and e.get("prompt_hash")


def test_a_failed_call_is_logged_and_raised(choice):
    d, run, _ = choice
    with pytest.raises(ProviderError):
        run({}, fail=True)
    (e,) = [e for e in read_events(d) if e["step"] == "generate"]
    assert e["kind"] == "choice_fix" and e["code"] == 1


def test_report_lists_what_happened_after_the_review_blocked():
    from src.core.report import to_markdown
    redo = [{"at": "T1", "step": "review_redo", "redo": "plan", "findings": [{"question_id": "q10", "category": "ambiguity", "fix_in": "questions", "reason": "C overlaps"}]},
            {"at": "T2", "step": "review_redo", "redo": "stop", "limit": "plan", "findings": [{"question_id": None, "category": "consistency", "fix_in": "transcript", "reason": ""}]}]
    report = {"set_id": "x", "verdict": "needs_human", "reasons": [], "gate": [], "warnings": [], "ai": None, "review_redo": redo}
    text = to_markdown(report)
    assert "## AI 審稿擋下後的處理" in text and "T1 退回 plan 重抽" in text and "q10：選項／題目卷（C overlaps）" in text
    assert "T2 到上限，停下來等人" in text and "整份：對話" in text


def test_blocked_choice_set_goes_back_to_plan_with_the_real_ai_calls(tmp_path, fake, monkeypatch):
    """整段（假 claude）：審稿擋下 → choice_fix 判在選項 → 重出 plan（prompt 帶著審稿意見）→ 接著從題目卷往下跑。"""
    from src import orchestrator
    from src.cli import main
    from src.content import load_content
    from src.core.meta import load_meta
    from .test_choice import values

    d = tmp_path / "s2-x"
    assert main(["draw", "--seed", "7", "--section", "2", "--out", str(d)]) == 0
    first, fixed = values(), values()
    fixed["matching"]["options"]["C"] = "has a waiting list"
    (tmp_path / "first.json").write_text(json.dumps(first))
    (tmp_path / "located.json").write_text(json.dumps({"fixes": [{"problem": 1, "fix_in": "questions", "reason": "C overlaps"}]}))
    (tmp_path / "fixed.json").write_text(json.dumps(fixed))
    fake.queue(tmp_path / "first.json", tmp_path / "located.json", tmp_path / "fixed.json")
    assert main(["generate", "plan", str(d), "--text", "claude"]) == 0
    assert main(["paper", str(d)]) == 0
    (d / "script.json").write_text(json.dumps(a_set(2)[2]))
    stages = []
    monkeypatch.setattr(orchestrator, "build_report", lambda d, content: {"gate": [OPTION]})
    monkeypatch.setattr(orchestrator, "run_stages", lambda set_dir, content, frm, until, flags, out: stages.append((frm, until, flags)) or 0)
    lines = []
    assert orchestrator._review_gate(d, load_content(), {"text": "claude"}, lines.append) == 0
    calls = fake.calls()
    assert len(calls) == 3
    assert "decide where each reviewer problem should be fixed" in calls[1]["prompt"] and "unused option C is too close" in calls[1]["prompt"]
    assert "A reviewer blocked the test you planned" in calls[2]["prompt"] and "unused option C is too close" in calls[2]["prompt"]
    assert json.loads((d / "plan.json").read_text())["blocks"][1]["options"][2]["text"] == "has a waiting list"
    assert list((d / "responses").glob("plan.*.bak.json")) and not (d / "prompts" / "plan.feedback.md").exists()
    ((frm, until, flags),) = stages
    assert (frm, until) == ("paper", "ai_review") and flags["review-replans"] == 1
    assert load_meta(d)["retries"]["plan"] == 1
    redo = [e for e in read_events(d) if e["step"] == "review_redo"]
    assert [e["redo"] for e in redo] == ["plan"] and redo[0]["findings"][0]["reason"] == "C overlaps"
    assert [e["kind"] for e in read_events(d) if e["step"] == "generate"] == ["plan", "choice_fix", "plan"]
