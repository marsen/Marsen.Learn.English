"""出題備註：新題組的 note 在 script 的 evidence 裡，舊題組的 note 在 plan 裡。"""
import copy
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core.answer import note_of
from src.steps.ai_review import build_ai_review_prompt
from src.steps.bundle import answers_with_notes
from src.steps.plan import assemble_plan
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "good-0001"
TRAP = {"question_id": "q01", "trap": "distractor"}
PLAIN = {"question_id": "q01", "trap": "none"}


@pytest.mark.parametrize("answer, evidence, expected", [
    (TRAP, {"note": "t5 rejects it"}, "t5 rejects it"),          # 新題組的陷阱題
    (PLAIN, {"note": "extra"}, None),                            # 沒有陷阱的題目多寫，忽略
    ({**TRAP, "note": "old"}, {}, "old"),                        # 舊題組
    ({**PLAIN, "note": "old"}, None, "old"),                     # 舊題組沒有陷阱的題目，原樣保留
    (TRAP, {}, None),                                            # 都沒有
])
def test_note_of(answer, evidence, expected):
    assert note_of(answer, evidence) == expected


@pytest.fixture
def case():
    content = load_content(HERE / "golden")
    s = {n: json.loads((FIXTURE / f"{n}.json").read_text(encoding="utf-8")) for n in ["skeleton", "plan", "script", "paper"]}
    topic = next(t for t in content["topics"] if t["id"] == s["skeleton"]["topic"])
    return s, topic, content


def v16(s, topic, content):
    r = validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])
    return [i for i in r["issues"] if i["rule"] == "V16"]


def trap_ids(s):
    return [a["question_id"] for a in s["plan"]["answers"] if a["trap"] != "none"]


def test_v16_warns_when_trap_question_has_no_note(case):
    s, topic, content = case
    for e in s["script"]["evidence"]:
        e.pop("note", None)
    for a in s["plan"]["answers"]:
        a.pop("note", None)
    found = v16(s, topic, content)
    assert sorted(i["question_id"] for i in found) == sorted(trap_ids(s))
    assert all(i["level"] == "warn" and i.get("message_en") for i in found)


def test_v16_quiet_with_note_in_evidence_or_old_plan(case):
    s, topic, content = case
    new = copy.deepcopy(s)
    for e in new["script"]["evidence"]:
        e["note"] = "how it appears"
    assert v16(new, topic, content) == []
    old = copy.deepcopy(s)
    for a in old["plan"]["answers"]:
        a["note"] = "old note"
    assert v16(old, topic, content) == []


def test_bundle_merges_notes_without_touching_plan():
    plan = {"set_id": "x", "answers": [{"question_id": "q01", "trap": "distractor"}, {"question_id": "q02", "trap": "none"}]}
    before = copy.deepcopy(plan)
    script = {"evidence": [{"question_id": "q01", "note": "t5 rejects it"}, {"question_id": "q02", "note": "extra"}]}
    out = answers_with_notes(plan, script)
    assert out["answers"][0]["note"] == "t5 rejects it"
    assert "note" not in out["answers"][1]
    assert plan == before


def test_plan_ignores_note_from_ai():
    skeleton = {"topic": "t", "variant": "v", "recipe": "r", "seed": 1,
                "slots": [{"question_id": "q01", "field_id": "f", "type": "word", "trap": "none", "answer_policy": "exact_word"}]}
    plan = assemble_plan(skeleton, {"values": [{"question_id": "q01", "answer": "a", "note": "stale"}]}, "x")
    assert "note" not in plan["answers"][0]


def test_ai_review_prompt_uses_note_from_evidence(tmp_path):
    content = load_content(HERE / "golden")
    s = {n: json.loads((FIXTURE / f"{n}.json").read_text(encoding="utf-8")) for n in ["plan", "script", "paper"]}
    q = next(a["question_id"] for a in s["plan"]["answers"] if a["trap"] != "none")
    next(e for e in s["script"]["evidence"] if e["question_id"] == q)["note"] = "NOTE-FROM-EVIDENCE"
    assert "NOTE-FROM-EVIDENCE" in build_ai_review_prompt(lambda f: s[f.removesuffix(".json")], content, FIXTURE)


def test_ai_review_prompt_explains_marking_rules():
    content = load_content(HERE / "golden")
    s = {n: json.loads((FIXTURE / f"{n}.json").read_text(encoding="utf-8")) for n in ["plan", "script", "paper"]}
    prompt = build_ai_review_prompt(lambda f: s[f.removesuffix(".json")], content, FIXTURE)
    for a in s["plan"]["answers"]:
        assert f"marking={a['answer_policy']}" in prompt
    for rule in ["exact_word", "digits_only", "number_word", "date_equivalence"]:
        assert f"- {rule}:" in prompt
