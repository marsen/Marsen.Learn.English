"""#320（#309 AC-1）：可接受答案（accepted）不能超過題目說明的字數上限（冠詞也算）。每種題型都看，日期也是。
plan 那一步：標準答案在上限內就直接剔除超字數的寫法並記錄，標準答案本身超過才擋下重寫；驗證 V25 再擋一次。"""
import json
from pathlib import Path

import pytest

from src import orchestrator
from src.content import load_content
from src.core.answer import count_words, over_limit_forms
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
    (word("23 September", ["the 23rd of September"], "date_equivalence"), 2, ["the 23rd of September"]),   # 日期也檢查（#309）
    (word("84", ["eighty four"], "number_word"), 1, []),                                 # 整個寫成英文的數字算一個數字
    (word("text", ["text message"]), float("inf"), []),                                  # 沒寫上限
    (word("Hartwell Hotel", ["Hartwell Hotel"]), 2, []),                                 # 剛好上限：通過
    (word("hotel", ["the hotel"]), 1, ["the hotel"]),                                    # 冠詞算字
    (word("hotel", ["a hotel", "an hotel"]), 2, []),
    (word("part-time job", ["part-time job"]), 2, []),                                   # 連字號算 1 字
    (word("part-time job", ["a part-time job"]), 2, ["a part-time job"]),
    (word("3 days", ["3 days"]), 1, []),                                                 # 純數字不算字
    (word("23rd floor", ["the 23rd floor"]), 2, []),                                     # 序數（23rd）是數字，不算字
    (word("23rd floor", ["the 23rd floor"]), 1, ["the 23rd floor"]),
    (word("A", ["the long answer"], "letter"), 1, []),                                   # 單選、配對不看
])
def test_over_limit_forms(entry, limit, expected):
    assert over_limit_forms(entry, limit) == expected


SKELETON = {"topic": "t", "variant": "v", "recipe": "r", "seed": 1,
            "slots": [{"question_id": "q05", "field_id": "hotel_name", "type": "word", "trap": "none", "answer_policy": "exact_word"}]}


def values(*accepted):
    return {"values": [{"question_id": "q05", "answer": "Hartwell Hotel", "accepted": list(accepted)}]}


def test_plan_drops_accepted_form_over_the_limit_and_records_it():
    """#298 的實例「the Hartwell Hotel」：標準答案 Hartwell Hotel 在上限內，剔除那個寫法還有合格答案，直接剔除、記在 plan.json，不用重寫。"""
    assert plan_problems(SKELETON, values("the Hartwell Hotel"), limit=2) == []
    plan = assemble_plan(SKELETON, values("the Hartwell Hotel", "Hartwell"), "x", limit=2)
    assert plan["answers"][0]["accepted"] == ["Hartwell"]
    assert plan["dropped_accepted"] == [{"question_id": "q05", "form": "the Hartwell Hotel", "words": 3, "limit": 2}]


def test_plan_has_no_dropped_record_when_nothing_is_dropped():
    assert "dropped_accepted" not in assemble_plan(SKELETON, values("Hartwell"), "x", limit=2)


DATE_SKELETON = {"topic": "t", "variant": "v", "recipe": "r", "seed": 1,
                 "slots": [{"question_id": "q04", "field_id": "lost_date", "type": "date", "trap": "none", "answer_policy": "date_equivalence"}]}


def test_plan_drops_long_date_form_s1_lost_0003():
    """2026-12-13 s1-lost-0003 q04 的實例：日期題列了「the 17th of November」（3 字＋數字），TWO WORDS 放不下；
    其他寫法（17 November、17th November…）都合格，剔除那一個就好。"""
    v = {"values": [{"question_id": "q04", "answer": "17 November",
                     "accepted": ["November 17", "17th November", "November 17th", "the 17th of November"]}]}
    assert plan_problems(DATE_SKELETON, v, limit=2) == []
    plan = assemble_plan(DATE_SKELETON, v, "s1-lost-0003", limit=2)
    assert plan["answers"][0]["accepted"] == ["November 17", "17th November", "November 17th"]
    assert plan["dropped_accepted"] == [{"question_id": "q04", "form": "the 17th of November", "words": 3, "limit": 2}]


def test_plan_keeps_long_date_form_when_the_limit_allows_it():
    """反例：THREE WORDS 的題目，the 17th of November（3 字＋數字）剛好在上限內，不剔除。"""
    v = {"values": [{"question_id": "q04", "answer": "17 November", "accepted": ["the 17th of November"]}]}
    plan = assemble_plan(DATE_SKELETON, v, "x", limit=3)
    assert plan["answers"][0]["accepted"] == ["the 17th of November"] and "dropped_accepted" not in plan


def test_plan_blocks_when_the_answer_itself_is_over_the_limit():
    """標準答案本身超過上限：剔除可接受答案後沒有合格的答案，擋下並附回饋重寫。"""
    v = {"values": [{"question_id": "q05", "answer": "the Hartwell Hotel", "accepted": ["Hartwell"]}]}
    (problem,) = plan_problems(SKELETON, v, limit=2)
    assert problem.startswith("q05") and "the Hartwell Hotel" in problem and "at most 2" in problem
    with pytest.raises(AssembleError, match="the Hartwell Hotel"):
        assemble_plan(SKELETON, v, "x", limit=2)
    d = {"values": [{"question_id": "q04", "answer": "the 17th of November", "accepted": ["17 November"]}]}
    assert plan_problems(DATE_SKELETON, d, limit=2) != []
    with pytest.raises(AssembleError, match="the 17th of November"):
        assemble_plan(DATE_SKELETON, d, "x", limit=2)


@pytest.mark.parametrize("form, words", [
    ("17 November", 1), ("17th November", 1), ("November 17", 1), ("November 17th", 1),
    ("the 17th of November", 3), ("17th of November", 2), ("17 November 2026", 1),
    ("£50", 0), ("50 pounds", 1), ("7:30", 0), ("1,200", 0), ("20%", 0),
])
def test_count_words_follows_ielts_convention(form, words):
    """雅思慣例：數字（17、17th、£50、7:30）不算字，月份、冠詞、介系詞都算字。"""
    assert count_words(form) == words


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


def test_v25_skips_forms_that_bundling_drops():
    """標準答案在上限內：超字數的寫法打包時會自動剔除，V25 不擋（重驗舊題組不會因此卡住）。"""
    content, s, topic = good_set()
    assert v25(s, content, topic) == []
    a = next(a for a in s["plan"]["answers"] if a["answer"] == "Harlow Road")
    a["accepted"] = ["the Harlow Road"]
    assert v25(s, content, topic) == []
    d = next(a for a in s["plan"]["answers"] if a["answer_policy"] == "date_equivalence")
    d["accepted"] = ["14th March", "the 14th of March"]                                  # 手改加回日期的長寫法
    assert v25(s, content, topic) == []


def test_v25_blocks_when_the_answer_itself_is_over_the_limit():
    """標準答案本身也超過上限：剔除寫法救不回來，V25 擋。"""
    content, s, topic = good_set()
    a = next(a for a in s["plan"]["answers"] if a["answer_policy"] == "date_equivalence")
    a["answer"], a["accepted"] = "the 14th of March", ["the 14th of March 2026"]
    issues = v25(s, content, topic)
    assert [i["question_id"] for i in issues] == [a["question_id"]] and issues[0]["level"] == "block"
    assert "the 14th of March 2026" in issues[0]["message"]


def test_auto_rewrite_does_not_rewrite_the_talk_for_v25(tmp_path, monkeypatch):
    """V25 是 plan 的問題，重寫對話修不好：不重寫，直接停下說明要重做 plan。"""
    called = []
    monkeypatch.setattr(orchestrator, "_rewrite_script", lambda *a, **k: called.append(a) or 0)
    lines = []
    code = orchestrator._auto_rewrite(tmp_path, {}, {"text": "claude"}, lines.append,
                                      "擋  V25 q05  可接受答案「the Hartwell Hotel」超過說明的字數上限\n未通過")
    assert code == 1 and called == []
    assert "plan" in "\n".join(lines) and "--from plan" in "\n".join(lines)


def test_run_drops_an_accepted_form_over_the_limit_without_replanning(tmp_path, fake):
    """自動模式：plan 回了超字數的可接受答案，標準答案在上限內：直接剔除、記錄，不用重寫，最後的 plan.json 沒有超字數的寫法。"""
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
    assert code == 0 and "自動重寫" not in err
    assert len(fake.calls()) == 1
    plan = json.loads((d / "plan.json").read_text())
    assert all(over_limit_forms(a, 2) == [] for a in plan["answers"])
    assert plan["dropped_accepted"] == [{"question_id": q, "form": "the Hartwell Hotel", "words": 3, "limit": 2}]


def test_generate_says_which_forms_were_dropped(tmp_path):
    """剔除的寫法寫入 plan.json 之後也印出來，不只躺在檔案裡。"""
    from tests.test_auto import cli
    from tests.test_run import plan_response
    d = tmp_path / "s1-auto-0310"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    bad = plan_response(d)
    sk = json.loads((d / "skeleton.json").read_text())
    q = next(s["question_id"] for s in sk["slots"] if s["answer_policy"] == "exact_word")
    next(v for v in bad["values"] if v["question_id"] == q)["accepted"] = ["the Hartwell Hotel"]
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    code, out, _ = cli("assemble", "plan", d, tmp_path / "bad.json")
    assert code == 0 and f"{q} 剔除可接受答案「the Hartwell Hotel」：3 字" in out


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


def test_bundle_drops_over_limit_forms_of_an_old_set(tmp_path):
    """V25 之前驗過的舊題組（指紋鏈最新）：重新打包時把超字數寫法從 set.json 剔除、列在 warnings；
    工作資料夾一個檔都不改，指紋鏈照樣是最新的（稿子、審稿、錄音都不會過期）。"""
    from src.core.meta import check_chain, load_meta, read_set
    from src.steps.bundle import prepare_bundle
    d, q = over_limit_fixture(tmp_path)
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    prep = prepare_bundle(d, load_content())
    assert prep["ok"], prep["problems"]
    a = next(a for a in prep["set_json"]["answers"]["answers"] if a["question_id"] == q)
    assert "the Northgate branch" not in a["accepted"] and a["answer"] == "Northgate"
    assert f"{q} 剔除可接受答案「the Northgate branch」：3 字，超過說明的字數上限 2 字" in prep["warnings"]
    assert {p: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before
    assert all(o["state"] == "ok" for o in check_chain(load_meta(d), read_set(d), load_content()) if o["stage"] in ("plan", "script", "validate", "speak"))


def test_bundle_drops_an_over_limit_form_added_by_answer_fix(tmp_path):
    """answer_fix 補的寫法也會進 set.json，一樣剔除。"""
    from src.steps.bundle import prepare_bundle
    d, q = over_limit_fixture(tmp_path, accepted=(), fix=["the Northgate branch office"])
    prep = prepare_bundle(d, load_content())
    assert prep["ok"] and any("the Northgate branch office" in w for w in prep["warnings"])
    assert all("the Northgate branch office" not in a["accepted"] for a in prep["set_json"]["answers"]["answers"])


def test_bundle_refuses_when_the_answer_itself_is_over_the_limit(tmp_path):
    """標準答案本身也超過上限：剔除後沒有合格答案，不打包。"""
    from src.steps.bundle import prepare_bundle
    d, q = over_limit_fixture(tmp_path, accepted=("the Northgate branch office",))
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    a = next(a for a in plan["answers"] if a["question_id"] == q)
    a["answer"] = "the Northgate branch"
    (d / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    from tests.test_run import stamp_ready
    stamp_ready(d, load_content())
    prep = prepare_bundle(d, load_content())
    assert not prep["ok"] and "set_json" not in prep
    assert any(p.startswith(q) and "the Northgate branch office" in p and "標準答案本身也超過" in p for p in prep["problems"])


def test_bundle_command_writes_set_json_and_says_what_was_dropped(tmp_path):
    from tests.test_run import qgen
    d, q = over_limit_fixture(tmp_path)
    code, _, err = qgen("bundle", d, "--out", tmp_path / "out")
    assert code == 0 and f"注意：{q} 剔除可接受答案「the Northgate branch」" in err
    sj = json.loads((tmp_path / "out" / d.name / "set.json").read_text(encoding="utf-8"))
    assert all("the Northgate branch" not in a["accepted"] for a in sj["answers"]["answers"])


def test_plan_dropped_record_does_not_go_into_set_json(tmp_path):
    """plan.json 的 dropped_accepted 是出題紀錄，不進成品（set.json、考卷的 schema 不收多的欄位）。"""
    from src.steps.bundle import answers_with_notes
    plan = {"set_id": "x", "topic": "t", "answers": [], "dropped_accepted": [{"question_id": "q04"}]}
    assert "dropped_accepted" not in answers_with_notes(plan, {"evidence": []})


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
    got = sorted((h["kind"], h["set_id"], h["section"], h["question_id"], h["form"], h["action"]) for h in r["hits"])
    assert got == [("bundle", "exam-1", 1, q, "the Northgate branch", "drop"), ("bundle", "exam-1", 4, "q31", "coral reef", "drop"),
                   ("bundle", "s1-old-0001", None, q, "the Northgate branch", "drop"), ("workdir", "s1-bad-0001", None, q, "the Northgate branch", "drop")]
    assert r["bundles"] == 3 and r["workdirs"] == 2 and r["unreadable"] == []


def test_scan_command_is_read_only_and_prints_where(tmp_path):
    from tests.test_run import qgen
    bad, q = over_limit_fixture(tmp_path / "results" / "sets", "s1-bad-0001")
    before = {p: p.read_bytes() for p in (tmp_path / "results").rglob("*") if p.is_file()}
    code, out, _ = qgen("over-limit", tmp_path / "results")
    assert code == 0 and f"s1-bad-0001  {q}「the Northgate branch」上限 2 字  重新打包時自動剔除" in out and str(bad) in out
    assert {p: p.read_bytes() for p in (tmp_path / "results").rglob("*") if p.is_file()} == before
    code, out, _ = qgen("over-limit", "--json", tmp_path / "results")
    assert code == 0 and json.loads(out)["hits"][0]["form"] == "the Northgate branch"
    assert qgen("over-limit", tmp_path / "nowhere")[0] == 2


def test_exam_drops_over_limit_forms_and_says_so(tmp_path, monkeypatch, capsys):
    """完整考卷某一段有超字數寫法（標準答案在上限內）：exam 照樣合成，考卷裡沒有那個寫法，輸出列出剔除了什麼。"""
    from src.cli import main
    from tests.test_exam import _fake_speech, section4_set
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    s1, q = over_limit_fixture(tmp_path / "sets", "s1-bad-0001")
    s4 = section4_set(tmp_path)
    assert main(["exam", str(s1), str(s4)]) == 0
    out = capsys.readouterr().out
    assert f"注意：s1-bad-0001 {q} 剔除可接受答案「the Northgate branch」" in out
    (f,) = (tmp_path / "results" / "out" / "exams").glob("*/set.json")
    sec = next(x for x in json.loads(f.read_text(encoding="utf-8"))["sections"] if x["ielts_section"] == 1)
    assert all("the Northgate branch" not in a["accepted"] for a in sec["answers"]["answers"])
