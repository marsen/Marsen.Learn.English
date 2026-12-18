"""篩選 AI 審稿的意見（review_filter，#278）：只篩 info、warn／block 由程式保留、看得到計分規則、打包只帶留下的、放行結論不變、回填考卷只動意見。"""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from src import orchestrator
from src.backfill_filter import main as backfill, refuse_out
from src.content import load_content
from src.core.jsonio import dumps
from src.core.meta import check_chain, derive_status, load_meta, prompt_hash, read_set
from src.core.report import build_report, to_markdown
from src.errors import AssembleError
from src.steps.review_filter import build_filter_prompt, check_reply, filter_items, kept

from .test_ai_review import assemble, ok_response
from .test_run import qgen, stamped_fixture

INFO = {"question_id": "q02", "category": "naturalness", "severity": "info", "message": "INFO-A slightly stiff", "suggestion": ""}
INFO2 = {"question_id": None, "category": "other", "severity": "info", "message": "INFO-B whole talk", "suggestion": "x"}
WARN = {"question_id": "q03", "category": "naturalness", "severity": "warn", "message": "WARN-C odd phrase", "suggestion": ""}


def reply(*keeps):
    return {"notes": [{"n": n, "keep": k, "kind": 5 if k else None, "zh": f"意見{n}", "why": f"理由{n}"} for n, k in enumerate(keeps, 1)]}


def section(n, answers=None):
    return {"section": n, "paper": {"title": f"P{n}"}, "turns": [{"id": "t1", "speaker": "A", "text": "Hello."}],
            "answers": answers or [{"question_id": "q01", "answer": "x", "accepted": [], "answer_policy": "exact_word"}]}


# ---- 提示詞 ----

@pytest.mark.parametrize("n,rule", [(1, "date_equivalence"), (2, "rule `letter`"), (3, "rule `letter`"), (4, "word limit on the notes")])
def test_prompt_carries_the_marking_rules_of_each_section(n, rule):
    p = build_filter_prompt([section(n)], [{**INFO, "section": n}])
    assert "### How answers are marked" in p and rule in p and "marking=exact_word" in p


def test_prompt_numbers_only_the_notes_it_is_given_and_has_no_fixed_question():
    p = build_filter_prompt([section(1), section(4)], [{**INFO, "section": 1}, {**INFO2, "section": 4}])
    assert "[1] Section 1, q02: INFO-A" in p and "[2] Section 4, whole section: INFO-B" in p and "[3]" not in p
    tpl = (Path(__file__).resolve().parent.parent / "src/steps/review_filter/prompt.md").read_text(encoding="utf-8")
    assert not __import__("re").search(r"\bq\d{2}\b|Test \d{3}", tpl)                 # 提示詞不寫死題號或考卷


# ---- 回覆格式 ----

def test_reply_must_number_every_note_and_say_keep_or_drop():
    assert check_reply(reply(True, False), 2)[1]["keep"] is False
    with pytest.raises(AssembleError):
        check_reply(reply(True), 2)                                                  # 少一則
    with pytest.raises(AssembleError):
        check_reply({"notes": [{"n": 2, "keep": True}, {"n": 1, "keep": True}]}, 2)  # 順序錯
    with pytest.raises(AssembleError):
        check_reply({"notes": [{"n": 1, "keep": "yes"}]}, 1)
    with pytest.raises(AssembleError):
        check_reply("not json", 1)


def test_warn_and_block_are_kept_by_the_program_without_asking():
    items = filter_items([INFO, WARN, INFO2], reply(False, True))
    assert [(x["n"], x["keep"], x["by"]) for x in items] == [(1, False, "ai"), (None, True, "program"), (2, True, "ai")]
    assert kept([INFO, WARN, INFO2], items) == [WARN, INFO2]
    assert all(x["keep"] for x in filter_items([WARN], None))                       # 沒有 info：不用回覆


# ---- 指紋鏈 ----

def reviewed(tmp_path, findings):
    d = stamped_fixture(tmp_path)
    resp = ok_response(d)
    resp["findings"] = findings
    assert assemble(d, tmp_path, resp)[0] == 0
    return d


def filtered(tmp_path, findings, keeps):
    d = reviewed(tmp_path, findings)
    f = tmp_path / "filter.json"
    f.write_text(json.dumps(reply(*keeps)))
    code, _, err = qgen("assemble", "review_filter", d, f, "--model", "fake-f")
    assert code == 0, err
    return d


def states(d):
    return {o["stage"]: o["state"] for o in check_chain(load_meta(d), read_set(d), load_content())}


def test_old_sets_without_a_filter_keep_their_status(tmp_path):
    d = reviewed(tmp_path, [INFO])
    st = states(d)
    assert st["review_filter"] == "missing" and st["ai_review"] == "ok"
    assert derive_status(check_chain(load_meta(d), read_set(d), load_content())) == "voiced"


def test_filter_is_stamped_and_expires_with_the_review_or_its_own_prompt(tmp_path, monkeypatch):
    d = filtered(tmp_path, [INFO, WARN], [False])
    assert states(d)["review_filter"] == "ok"
    review_hash = prompt_hash("ai_review")
    from src.core import meta
    real = meta.prompt_hash
    monkeypatch.setattr(meta, "prompt_hash", lambda name, sec=1: "changed" if name == "review_filter" else real(name, sec))
    st = states(d)
    assert st["review_filter"] == "stale" and st["ai_review"] == "ok"                 # 改篩選的指示只讓篩選過期
    monkeypatch.undo()
    assert prompt_hash("ai_review") == review_hash
    assert assemble(d, tmp_path, {**ok_response(d), "findings": [INFO2]})[0] == 0    # 重審：篩選跟著過期
    assert states(d)["review_filter"] == "stale"


# ---- run ----

def test_run_filters_after_the_review_in_auto_mode_only(tmp_path, monkeypatch):
    d = reviewed(tmp_path, [INFO])
    stage = next(s for s in orchestrator.STAGES if s["name"] == "review_filter")
    content = load_content()
    assert orchestrator.NAMES.index("review_filter") == orchestrator.NAMES.index("ai_review") + 1
    assert orchestrator.decide(d, stage, content, {"text": "claude"})[0] == "run"
    assert orchestrator.decide(d, stage, content, {})[0] == "skip"                                       # 手動模式
    assert orchestrator.decide(d, stage, content, {"text": "claude", "no-ai-review": True})[0] == "skip"
    assert orchestrator.decide(d, stage, content, {"ai-review": True})[0] == "run"


def test_run_calls_the_ai_once_with_only_the_info_notes(tmp_path, fake):
    d = reviewed(tmp_path, [INFO, WARN])
    (tmp_path / "r.json").write_text(json.dumps(reply(False)))
    fake.queue(tmp_path / "r.json")
    code, _, err = qgen("run", d, "--from", "review_filter", "--until", "review_filter", "--text", "claude")
    assert code == 0, err
    [call] = fake.calls()
    assert "INFO-A" in call["prompt"] and "WARN-C" not in call["prompt"]
    items = json.loads((d / "review_filter.json").read_text())["items"]
    assert [x["keep"] for x in items] == [False, True] and states(d)["review_filter"] == "ok"


def test_no_info_notes_means_no_ai_call(tmp_path, fake):
    d = reviewed(tmp_path, [WARN])
    fake.queue("FAIL")
    code, _, err = qgen("run", d, "--from", "review_filter", "--until", "review_filter", "--text", "claude")
    assert code == 0, err
    assert fake.calls() == [] and states(d)["review_filter"] == "ok"
    assert json.loads((d / "review_filter.json").read_text())["items"][0]["by"] == "program"


def test_a_failed_filter_call_is_a_failed_step_and_drops_nothing(tmp_path, fake):
    d = reviewed(tmp_path, [INFO])
    fake.queue("GARBAGE")
    code, _, _ = qgen("run", d, "--from", "review_filter", "--until", "review_filter", "--text", "claude")
    assert code == 1 and not (d / "review_filter.json").exists()
    (tmp_path / "bad.json").write_text(json.dumps(reply(True, True)))                     # 則數不對：不採信
    (d / "responses" / "review_filter.failed.txt").unlink()
    fake.queue(tmp_path / "bad.json")
    code, _, _ = qgen("run", d, "--from", "review_filter", "--until", "review_filter", "--text", "claude")
    assert code == 1 and not (d / "review_filter.json").exists()


# ---- 打包、報告 ----

def bundle(d, tmp_path, name):
    code, _, err = qgen("bundle", d, "--out", tmp_path / name)
    return code, err, (json.loads((tmp_path / name / d.name / "set.json").read_text()) if code == 0 else None)


def test_bundle_carries_only_the_kept_notes_and_the_verdict_does_not_change(tmp_path):
    d = reviewed(tmp_path, [INFO, WARN, INFO2])
    code, err, before = bundle(d, tmp_path, "o1")
    assert code == 0 and "沒有篩選過" in err and len(before["provenance"]["ai_review"]["findings"]) == 3    # 舊題組：全部帶＋提醒
    f = tmp_path / "filter.json"
    f.write_text(json.dumps(reply(False, False)))
    assert qgen("assemble", "review_filter", d, f)[0] == 0
    code, err, after = bundle(d, tmp_path, "o2")
    assert code == 0 and "沒有篩選過" not in err
    assert [x["message"] for x in after["provenance"]["ai_review"]["findings"]] == [WARN["message"]]
    assert after["provenance"]["ai_review"]["verdict"] == before["provenance"]["ai_review"]["verdict"] == "needs_human"
    assert build_report(d, load_content())["gate"] == []


def test_only_info_dropped_keeps_a_pass_a_pass(tmp_path):
    d = filtered(tmp_path, [INFO, INFO2], [True, False])
    r = build_report(d, load_content())
    assert r["verdict"] == "pass"
    code, _, sj = bundle(d, tmp_path, "o")
    assert code == 0 and sj["provenance"]["ai_review"]["verdict"] == "pass" and len(sj["provenance"]["ai_review"]["findings"]) == 1


def test_stale_filter_stops_the_bundle(tmp_path):
    d = filtered(tmp_path, [INFO], [False])
    assert assemble(d, tmp_path, {**ok_response(d), "findings": [INFO, INFO2]})[0] == 0
    code, err, _ = bundle(d, tmp_path, "o")
    assert code == 1 and "篩選不是最新" in err and "--from review_filter" in err


def test_report_lists_the_dropped_notes_with_reasons(tmp_path):
    d = filtered(tmp_path, [INFO, WARN], [False])
    md = to_markdown(build_report(d, load_content()))
    assert "老師看得到 1 則，篩掉 1 則" in md and "篩掉的意見" in md and "意見1" in md and "理由1" in md


# ---- 回填完整考卷 ----

def exam_fixture(tmp_path):
    src = tmp_path / "repo" / "exams" / "12345678"
    src.mkdir(parents=True)
    audio = b"ID3" + b"\0" * 20000
    sha = hashlib.sha256(audio).hexdigest()
    w = lambda i, ruling: {"id": f"w0{i}", "source": "blind", "rule": "B2", "question_id": "q01", "message": f"W{i}", "ai_ruling": ruling}

    def sec(n, findings, warnings):
        return {"ielts_section": n, "source_set_id": f"s{n}-x-0001", "topic": "t", "title": "T", "first_question": 1, "last_question": 1,
                "paper": {"blocks": []}, "answers": {"answers": [{"question_id": "q01", "answer": "x", "accepted": [], "answer_policy": "exact_word"}]},
                "transcript": {"turns": [{"id": f"s{n}-t1", "speaker": "A", "text": "Hi."}], "evidence": []},
                "provenance": {"ai_review": {"model": "m", "verdict": "needs_human", "findings": findings}, "warnings": warnings}}
    exam = {"schema_version": 3, "schema_minor": 1, "set_id": "12345678", "title": "Test 999", "question_count": 2,
            "sections": [sec(1, [INFO, WARN], [w(1, "ok"), w(2, "problem")]), sec(4, [INFO2], [])],
            "timing": {"events": []}, "audio": {"file": "audio.mp3", "bytes": len(audio), "sha256": sha, "seconds": 1.5}, "ai_review_verdict": "needs_human"}
    (src / "set.json").write_text(dumps(exam) + "\n", encoding="utf-8")
    (src / "audio.mp3").write_bytes(audio)
    return src, exam


def test_backfill_keeps_everything_but_the_dropped_notes(tmp_path, fake):
    src, exam = exam_fixture(tmp_path)
    (tmp_path / "r.json").write_text(json.dumps(reply(False, True)))
    fake.queue(tmp_path / "r.json")
    out = tmp_path / "filtered"
    assert backfill([str(src), "--out", str(out)], out=lambda m: None) == 0
    assert len(fake.calls()) == 1                                                   # 一份考卷一次
    new = json.loads((out / "12345678" / "set.json").read_text())
    s1, s4 = new["sections"][0]["provenance"], new["sections"][1]["provenance"]
    assert [f["message"] for f in s1["ai_review"]["findings"]] == [WARN["message"]] and s4["ai_review"]["findings"] == [INFO2]
    assert [w["id"] for w in s1["warnings"]] == ["w02"]                            # 誤報的示警不帶
    rest = copy.deepcopy(new)
    rest["sections"] = exam["sections"]
    assert rest == exam                                                             # 其他內容不變
    assert (out / "12345678" / "audio.mp3").read_bytes() == (src / "audio.mp3").read_bytes()
    rec = json.loads((out / "12345678" / "review_filter.json").read_text())
    assert rec["counts"] == {"findings": [3, 2], "warnings": [2, 1]} and rec["status"] == "ok"
    assert [w["id"] for w in rec["dropped_warnings"]] == ["w01"]
    # 再跑一次：沿用回覆，不再呼叫
    assert backfill([str(src), "--out", str(out)], out=lambda m: None) == 0 and len(fake.calls()) == 1


def test_backfill_failure_keeps_all_notes(tmp_path, fake):
    src, exam = exam_fixture(tmp_path)
    fake.queue("GARBAGE")
    out = tmp_path / "filtered"
    assert backfill([str(src), "--out", str(out)], out=lambda m: None) == 0
    new = json.loads((out / "12345678" / "set.json").read_text())
    assert [s["provenance"]["ai_review"]["findings"] for s in new["sections"]] == [s["provenance"]["ai_review"]["findings"] for s in exam["sections"]]
    assert json.loads((out / "12345678" / "review_filter.json").read_text())["status"] == "failed"


def test_backfill_refuses_output_inside_a_repo(tmp_path, fake):
    src, _ = exam_fixture(tmp_path)
    (tmp_path / "repo" / ".git").mkdir()
    assert refuse_out(tmp_path / "repo" / "anything", [src]) is not None
    assert refuse_out(Path(__file__).resolve().parent / "x", []) is not None       # 這支程式自己的 repo
    assert refuse_out(tmp_path / "elsewhere", [src]) is None
    assert backfill([str(src), "--out", str(tmp_path / "repo" / "out")], out=lambda m: None) == 2 and fake.calls() == []


def test_backfill_self_check_catches_a_changed_audio(tmp_path, fake, monkeypatch):
    src, _ = exam_fixture(tmp_path)
    fake.queue("FAIL")
    import src.backfill_filter as bf
    monkeypatch.setattr(bf.shutil, "copyfile", lambda a, b: Path(b).write_bytes(b"other"))
    out = tmp_path / "filtered"
    assert backfill([str(src), "--out", str(out)], out=lambda m: None) == 1
    assert not (out / "12345678" / "set.json").exists() and not (out / "12345678" / "audio.mp3").exists()
    assert any("sha256" in p for p in json.loads((out / "12345678" / "review_filter.json").read_text())["problems"])



def test_exam_renumbers_the_kept_notes(tmp_path):
    from src.exam import section_entry
    from src.steps.bundle import prepare_bundle
    d = filtered(tmp_path, [INFO, WARN], [False])
    sj = prepare_bundle(d, load_content())["set_json"]
    entry = section_entry({**sj, "ielts_section": 4}, 31)
    assert [(f["question_id"], f["message"]) for f in entry["provenance"]["ai_review"]["findings"]] == [("q33", WARN["message"])]
