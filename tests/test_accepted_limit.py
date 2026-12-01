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


# ---- #312：已經打包的舊題組。打包前再算一次完整答案清單的字數，掃描列出已做好的成品 ----

def over_limit_fixture(tmp_path, name="s1-fix-0312", accepted=("the Northgate branch",), fix=None):
    """V25 之前就驗過、登記成最新的舊題組：plan.json 已經有超字數的寫法，指紋鏈照樣是最新的。"""
    import shutil

    from tests.test_run import FIX, stamp_ready
    d = tmp_path / name
    shutil.copytree(FIX / "set-sample", d)
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    a = next(a for a in plan["answers"] if a["answer"] == "Northgate")
    a["accepted"] = list(accepted)
    (d / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    if fix:
        (d / "answer_fix.json").write_text(json.dumps({"added": [{"question_id": a["question_id"], "accepted": fix}]}), encoding="utf-8")
    return stamp_ready(d, load_content()), a["question_id"]


def test_bundle_refuses_an_old_set_whose_accepted_form_is_over_the_limit(tmp_path):
    """驗證是 V25 之前登記的（指紋鏈最新），重新打包也要擋：照完整答案清單再算一次字數。"""
    from src.steps.bundle import prepare_bundle
    d, q = over_limit_fixture(tmp_path)
    prep = prepare_bundle(d, load_content())
    assert not prep["ok"] and "set_json" not in prep
    assert any(p.startswith(q) and "the Northgate branch" in p and "2 字" in p for p in prep["problems"])


def test_bundle_refuses_an_over_limit_form_added_by_answer_fix(tmp_path):
    """answer_fix 補的寫法也會進 set.json，一樣要擋。"""
    from src.steps.bundle import prepare_bundle
    d, q = over_limit_fixture(tmp_path, accepted=(), fix=["the Northgate branch office"])
    prep = prepare_bundle(d, load_content())
    assert not prep["ok"] and any("the Northgate branch office" in p for p in prep["problems"])


def test_bundle_command_exits_1_and_says_why(tmp_path):
    from tests.test_run import qgen
    d, _ = over_limit_fixture(tmp_path)
    code, _, err = qgen("bundle", d, "--out", tmp_path / "out")
    assert code == 1 and "不能打包" in err and "the Northgate branch" in err
    assert not (tmp_path / "out").exists()


def test_bundle_allows_article_forms_within_the_limit(tmp_path):
    """程式補的冠詞寫法本來就不超過上限；在上限內的寫法照常打包。"""
    from src.steps.bundle import prepare_bundle
    d, _ = over_limit_fixture(tmp_path, accepted=("Northgate branch",))
    prep = prepare_bundle(d, load_content())
    assert prep["ok"], prep["problems"]


def test_scan_lists_over_limit_forms_in_bundles_exams_and_work_folders(tmp_path):
    from src.over_limit import scan
    from tests.test_run import qgen
    good, _ = over_limit_fixture(tmp_path / "results" / "sets", "s1-good-0001", accepted=("Northgate branch",))
    assert qgen("bundle", good, "--out", tmp_path / "results" / "out")[0] == 0
    bad, q = over_limit_fixture(tmp_path / "results" / "sets", "s1-bad-0001")
    # 打包出去的成品：單一題組 2.x，和完整考卷 3.x（每段看自己的題目卷說明）
    sj = json.loads((tmp_path / "results" / "out" / "s1-good-0001" / "set.json").read_text(encoding="utf-8"))
    a = next(a for a in sj["answers"]["answers"] if a["question_id"] == q)
    a["accepted"] = [*a["accepted"], "the Northgate branch"]
    (tmp_path / "results" / "upload" / "s1-old-0001").mkdir(parents=True)
    (tmp_path / "results" / "upload" / "s1-old-0001" / "set.json").write_text(json.dumps({**sj, "set_id": "s1-old-0001"}), encoding="utf-8")
    exam = {"set_id": "exam-1", "sections": [
        {"ielts_section": 1, "paper": {"blocks": [{"type": "form", "form": sj["paper"]}]}, "answers": sj["answers"]},
        {"ielts_section": 4, "paper": {"blocks": [{"type": "form", "form": {"instruction": "Write ONE WORD ONLY for each answer."}}]},
         "answers": {"answers": [word("reef", ["coral reef"]) | {"question_id": "q31"}]}},
        {"ielts_section": 2, "paper": {"blocks": [{"type": "choice"}]}, "answers": {"answers": [word("A", ["the long answer"], "letter")]}}]}
    (tmp_path / "results" / "out" / "exams" / "exam-1").mkdir(parents=True)
    (tmp_path / "results" / "out" / "exams" / "exam-1" / "set.json").write_text(json.dumps(exam), encoding="utf-8")

    r = scan([tmp_path / "results"])
    got = sorted((h["kind"], h["set_id"], h["section"], h["question_id"], h["form"]) for h in r["hits"])
    assert got == [("bundle", "exam-1", 1, q, "the Northgate branch"), ("bundle", "exam-1", 4, "q31", "coral reef"),
                   ("bundle", "s1-old-0001", None, q, "the Northgate branch"), ("workdir", "s1-bad-0001", None, q, "the Northgate branch")]
    assert r["bundles"] == 3 and r["workdirs"] == 2 and r["unreadable"] == []


def test_scan_command_is_read_only_and_prints_where(tmp_path):
    from tests.test_run import qgen
    bad, q = over_limit_fixture(tmp_path / "results" / "sets", "s1-bad-0001")
    before = {p: p.read_bytes() for p in (tmp_path / "results").rglob("*") if p.is_file()}
    code, out, _ = qgen("over-limit", tmp_path / "results")
    assert code == 0 and f"s1-bad-0001  {q}「the Northgate branch」上限 2 字" in out and str(bad) in out
    assert {p: p.read_bytes() for p in (tmp_path / "results").rglob("*") if p.is_file()} == before
    code, out, _ = qgen("over-limit", "--json", tmp_path / "results")
    assert code == 0 and json.loads(out)["hits"][0]["form"] == "the Northgate branch"
    assert qgen("over-limit", tmp_path / "nowhere")[0] == 2


def test_exam_refuses_when_one_section_has_an_over_limit_form(tmp_path, monkeypatch, capsys):
    """完整考卷某一段有超字數寫法：exam 結束碼 1，工作資料夾（results/exams）和輸出（results/out）都不建立，也不錄音。"""
    from src.cli import main
    from tests.test_exam import _fake_speech, section4_set
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    calls = []
    _fake_speech(monkeypatch, calls)
    s1, q = over_limit_fixture(tmp_path / "sets", "s1-bad-0001")
    s4 = section4_set(tmp_path)
    assert main(["exam", str(s1), str(s4)]) == 1
    err = capsys.readouterr().err
    assert "s1-bad-0001 不能合成" in err and q in err and "the Northgate branch" in err
    assert calls == []
    assert not (tmp_path / "results" / "exams").exists() and not (tmp_path / "results" / "out").exists()
