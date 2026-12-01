"""#320（#309 AC-1）：可接受答案（accepted）不能超過題目說明的字數上限（冠詞也算）。plan 那一步擋下重寫，驗證 V25 再擋一次。"""
import json
from pathlib import Path

import pytest

from src import orchestrator
from src.content import load_content
from src.core.answer import over_limit_forms
from src.errors import AssembleError
from src.steps.plan import assemble_plan, limit_of, plan_problems
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent


def word(answer, accepted, policy="exact_word"):
    return {"question_id": "q05", "answer": answer, "accepted": accepted, "type": "word", "answer_policy": policy}


@pytest.mark.parametrize("entry, limit, expected", [
    (word("Hartwell Hotel", ["the Hartwell Hotel"]), 2, ["the Hartwell Hotel"]),        # #298 的實例
    (word("Hartwell Hotel", ["Hartwell"]), 2, []),
    (word("twice", ["two times"]), 2, []),
    (word("2 times", ["two times", "2 times"]), 2, []),                                 # 數字不算字
    (word("reef", ["the reef", "coral reef"]), 1, ["the reef", "coral reef"]),          # Section 4：ONE WORD ONLY
    (word("23 September", ["the 23rd of September"], "date_equivalence"), 2, []),        # 日期、數字題評分看值，不檢查
    (word("84", ["eighty four"], "number_word"), 1, []),
    (word("text", ["text message"]), float("inf"), []),                                  # 沒寫上限
    (word("Hartwell Hotel", ["Hartwell Hotel"]), 2, []),                                 # 剛好上限：通過
    (word("hotel", ["the hotel"]), 1, ["the hotel"]),                                    # 冠詞算字
    (word("hotel", ["a hotel", "an hotel"]), 2, []),
    (word("part-time job", ["part-time job"]), 2, []),                                   # 連字號算 1 字
    (word("part-time job", ["a part-time job"]), 2, ["a part-time job"]),
    (word("3 days", ["3 days"]), 1, []),                                                 # 純數字不算字
    (word("23rd floor", ["the 23rd floor"]), 2, ["the 23rd floor"]),                     # 帶字母的數字（23rd）算字
])
def test_over_limit_forms(entry, limit, expected):
    assert over_limit_forms(entry, limit) == expected


SKELETON = {"topic": "t", "variant": "v", "recipe": "r", "seed": 1,
            "slots": [{"question_id": "q05", "field_id": "hotel_name", "type": "word", "trap": "none", "answer_policy": "exact_word"}]}


def values(*accepted):
    return {"values": [{"question_id": "q05", "answer": "Hartwell Hotel", "accepted": list(accepted)}]}


def test_plan_rejects_accepted_form_over_the_limit():
    (problem,) = plan_problems(SKELETON, values("the Hartwell Hotel"), limit=2)
    assert "the Hartwell Hotel" in problem and "at most 2" in problem and problem.startswith("q05")
    with pytest.raises(AssembleError, match="the Hartwell Hotel"):
        assemble_plan(SKELETON, values("the Hartwell Hotel"), "x", limit=2)


def test_plan_accepts_forms_within_the_limit():
    assert plan_problems(SKELETON, values("Hartwell"), limit=2) == []
    assert plan_problems(SKELETON, values("Hartwell Hotel", "Hartwell"), limit=2) == []          # 剛好上限
    assert assemble_plan(SKELETON, values("Hartwell"), "x", limit=2)["answers"][0]["accepted"] == ["Hartwell"]


def test_limit_comes_from_the_topic_snapshot_then_the_paper(tmp_path):
    def loader(files):
        def load(n):
            if n not in files:
                raise FileNotFoundError(n)
            return files[n]
        return load
    snap = {"topic": {"form": {"instruction": "Write NO MORE THAN TWO WORDS AND/OR A NUMBER for each answer."}}}
    assert limit_of(loader({"content.json": snap})) == 2
    assert limit_of(loader({"paper.json": {"instruction": "Write ONE WORD ONLY for each answer."}})) == 1
    assert limit_of(loader({})) == float("inf")


def good_set():
    content = load_content(HERE / "golden")
    s = {n: json.loads((HERE / "fixtures/good-0001" / f"{n}.json").read_text(encoding="utf-8")) for n in ["skeleton", "plan", "script", "paper"]}
    topic = next(t for t in content["topics"] if t["id"] == s["skeleton"]["topic"])
    return content, s, topic


def v25(s, content, topic):
    return [i for i in validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])["issues"] if i["rule"] == "V25"]


def test_v25_blocks_accepted_form_over_the_limit():
    content, s, topic = good_set()
    assert v25(s, content, topic) == []
    a = next(a for a in s["plan"]["answers"] if a["answer"] == "Harlow Road")
    a["accepted"] = ["the Harlow Road"]
    (issue,) = v25(s, content, topic)
    assert issue["level"] == "block" and issue["question_id"] == a["question_id"] and "the Harlow Road" in issue["message"]


def test_auto_rewrite_does_not_rewrite_the_talk_for_v25(tmp_path, monkeypatch):
    """V25 是 plan 的問題，重寫對話修不好：不重寫，直接停下說明要重做 plan。"""
    called = []
    monkeypatch.setattr(orchestrator, "_rewrite_script", lambda *a, **k: called.append(a) or 0)
    lines = []
    code = orchestrator._auto_rewrite(tmp_path, {}, {"text": "claude"}, lines.append,
                                      "擋  V25 q05  可接受答案「the Hartwell Hotel」超過說明的字數上限\n未通過")
    assert code == 1 and called == []
    assert "plan" in "\n".join(lines) and "--from plan" in "\n".join(lines)


def test_run_auto_replans_when_an_accepted_form_is_over_the_limit(tmp_path, fake):
    """自動模式：plan 回了超字數的可接受答案，附回饋重寫一次，最後的 plan.json 沒有超字數的寫法。"""
    from tests.test_auto import cli
    from tests.test_run import plan_response
    d = tmp_path / "s1-auto-0309"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    good = plan_response(d)
    sk = json.loads((d / "skeleton.json").read_text())
    q = next(s["question_id"] for s in sk["slots"] if s["answer_policy"] == "exact_word")
    bad = json.loads(json.dumps(good))
    next(v for v in bad["values"] if v["question_id"] == q)["accepted"] = ["the Hartwell Hotel"]
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    (tmp_path / "good.json").write_text(json.dumps(good))
    fake.queue(tmp_path / "bad.json", tmp_path / "good.json")
    code, _, err = cli("run", d, "--text", "claude", "--until", "plan")
    assert code == 0 and "自動重寫（第 1 次）" in err
    calls = fake.calls()
    assert len(calls) == 2 and "the Hartwell Hotel" in calls[1]["prompt"].split("automatic checker")[1]
    plan = json.loads((d / "plan.json").read_text())
    assert all(over_limit_forms(a, 2) == [] for a in plan["answers"])
