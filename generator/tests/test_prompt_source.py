"""#304：AI 步驟真正讀的指示檔，和指紋（meta.json、events.jsonl）算的是同一個檔。
新增 prompt.s<N>.md 時，步驟要真的用它、指紋也要跟著變，題組才會正確過期。"""
import json
import shutil
from pathlib import Path

import pytest

from src.core import prompt_kit
from src.core.artifact import hash_of
from src.core.events import usage_event
from src.core.meta import check_chain, new_meta, prompt_hash, read_set, stamp
from src.steps import AI_STEPS
from src.steps.answer_fix import fix_answers
from tests.test_answer_fix import GATE, PAPER, SCRIPT, answer

ROOT = Path(__file__).resolve().parent.parent
MARK = "SECTION-THREE-ONLY-INSTRUCTIONS {{FORM}} {{TRANSCRIPT}}"


@pytest.fixture
def steps(tmp_path, monkeypatch):
    """把 src/steps 複製一份，讓測試可以加專用指示檔而不動到真的檔案。"""
    copy = tmp_path / "steps"
    shutil.copytree(ROOT / "src" / "steps", copy)
    monkeypatch.setattr(prompt_kit, "STEPS_DIR", copy)
    return copy


def _blind_prompt(section):
    files = {"paper.json": {"title": "T", "instruction": "I", "rows": []}, "script.json": {"turns": [{"speaker": "A", "text": "hi"}]},
             "skeleton.json": {"ielts_section": section} if section != 1 else {}}
    return AI_STEPS["blind"].prompt(files.get, None, None)


def test_blind_uses_its_section_file_once_it_exists(steps):
    before = _blind_prompt(3)
    assert "SECTION-THREE-ONLY" not in before
    (steps / "blind" / "prompt.s3.md").write_text(MARK, encoding="utf-8")
    assert _blind_prompt(3).startswith("SECTION-THREE-ONLY")
    assert _blind_prompt(1) == before == _blind_prompt(2)            # Section 1 和沒有專用檔的 section 照舊


def _section3_set(tmp_path):
    d = tmp_path / "s3-fix-0001"
    shutil.copytree(ROOT / "tests" / "fixtures" / "set-sample", d)
    sk = json.loads((d / "skeleton.json").read_text())
    (d / "skeleton.json").write_text(json.dumps({**sk, "ielts_section": 3}))
    return d


def test_blind_fingerprint_follows_the_section_file(tmp_path, steps):
    d = _section3_set(tmp_path)
    set_ = read_set(d)
    meta = new_meta(d, set_["skeleton"])
    for stage in ("skeleton", "plan", "script", "paper", "validate", "blind"):
        stamp(meta, set_, stage, {"ok": True, "block": 0, "warn": 0} if stage == "validate" else {"warnings": 0} if stage == "blind" else None)

    def blind_state():
        return next(r for r in check_chain(meta, set_, None) if r["stage"] == "blind")

    assert blind_state()["state"] == "ok"
    old = prompt_hash("blind", 3)
    (steps / "blind" / "prompt.s3.md").write_text(MARK, encoding="utf-8")
    assert prompt_hash("blind", 3) == hash_of(MARK) != old
    assert blind_state() == {"stage": "blind", "state": "stale", "reason": "blind prompt 已改"}


@pytest.mark.parametrize("kind", ["blind", "answer_fix", "plan"])
def test_event_fingerprint_is_the_file_the_step_reads(tmp_path, steps, kind):
    d = _section3_set(tmp_path)
    (steps / kind / "prompt.s3.md").write_text(MARK, encoding="utf-8")
    assert usage_event(kind, d, {})["prompt_hash"] == hash_of(MARK)
    (d / "skeleton.json").write_text(json.dumps({"seed": 1}))         # 沒寫 section 就是 Section 1
    assert usage_event(kind, d, {})["prompt_hash"] == hash_of((steps / kind / "prompt.md").read_text(encoding="utf-8"))


def test_answer_fix_uses_its_section_file(tmp_path, steps, monkeypatch):
    d = tmp_path / "set"
    (d / "responses").mkdir(parents=True)
    for name, body in (("paper", PAPER), ("script", SCRIPT), ("skeleton", {"ielts_section": 3}),
                       ("plan", {"answers": [answer("lunchtime", wrong_value="noon"), answer("37", "q02", "number", "digits_only")]})):
        (d / f"{name}.json").write_text(json.dumps(body))
    (steps / "answer_fix" / "prompt.s3.md").write_text("SECTION-THREE-ONLY {{FORM}} {{TRANSCRIPT}} {{ANSWERS}} {{PROBLEMS}}", encoding="utf-8")
    prompts = []
    monkeypatch.setattr("src.steps.answer_fix.get_text_provider",
                        lambda name, model=None: {"generate": lambda kind, prompt, dir: prompts.append(prompt) or {"status": "done", "data": {"fixes": []}}})
    fix_answers(d, GATE, {"text": "claude"}, lambda _: None)
    assert prompts and prompts[0].startswith("SECTION-THREE-ONLY")


def test_existing_sets_keep_their_fingerprints():
    """現在 blind、answer_fix 都沒有專用檔：每個 section 的指紋和 Section 1 一樣，現有題組不會過期。"""
    for name in ("blind", "answer_fix"):
        assert {prompt_hash(name, n) for n in (1, 2, 3, 4)} == {prompt_hash(name, 1)}
