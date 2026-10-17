"""事件記錄、統計、doctor。"""
import json
import shutil
from pathlib import Path

from qgen import doctor
from qgen.core.events import format_summary, log_event, read_events, summarize
from qgen.nb_ui import review_table_html

from .test_run import FIX, qgen, stamped_fixture


def test_every_step_run_is_logged(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("validate", d)
    qgen("blind", d)
    qgen("review", d, "--by", "Marsen")
    ev = read_events(d)
    assert [e["step"] for e in ev] == ["validate", "blind-compare", "review"]
    assert ev[0]["code"] == (0 if ev[0]["ok"] else 1) and "block" in ev[0] and "at" in ev[0] and ev[0]["seconds"] >= 0
    assert ev[2]["code"] in (0, 1)


def test_viewing_commands_are_not_logged(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("status", d)
    qgen("run", d, "--dry-run")
    assert read_events(d) == []


def test_failed_step_is_logged_and_bad_lines_are_skipped(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("review", d)                                   # 沒給 --by → 用法錯誤
    assert read_events(d)[-1]["code"] == 2
    with open(d / "events.jsonl", "a", encoding="utf-8") as f:
        f.write("{壞掉的一行\n")
    assert len(read_events(d)) == 1


def test_no_log_without_meta(tmp_path):
    log_event(tmp_path, "validate", 0, 1.0)
    assert not (tmp_path / "events.jsonl").exists()


def test_summary(tmp_path):
    sets = tmp_path / "sets"
    d = sets / "s1-fix-0001"
    shutil.copytree(stamped_fixture(tmp_path / "a"), d)
    for i in range(2):
        log_event(d, "generate", 0, 60, kind="script", mode="claude", model="m")
    log_event(d, "validate", 1, 1, rules=["V3"])
    s = summarize(sets)
    assert s["sets"] == 1 and s["script_rewrites"] == 1 and s["steps"]["generate"]["runs"] == 2 and s["rules"] == {"V3": 1}
    text = format_summary(s)
    assert "重寫共 1 次" in text and "claude / m" in text and "V3" in text
    assert "還沒有題組" in format_summary(summarize(tmp_path / "empty"))


def test_doctor_reports_missing_optional_tools_as_warnings(tmp_path):
    rows = doctor.checks(lambda: {"topics": [1], "recipes": [1, 2]}, tmp_path / "sets", which=lambda n: None, run=lambda *a, **k: (_ for _ in ()).throw(OSError("no python")))
    levels = {label: lv for lv, label, _ in rows}
    assert levels["題庫"] == doctor.OK and levels["sets/"] == doctor.OK
    assert levels["claude 指令"] == doctor.WARN and levels["ffmpeg"] == doctor.WARN and levels["Kokoro 套件"] == doctor.WARN
    assert doctor.FAIL not in levels.values()


def test_doctor_fails_when_content_is_unreadable(tmp_path):
    def broken():
        raise FileNotFoundError("data/topics")
    rows = doctor.checks(broken, tmp_path / "sets", which=lambda n: "x")
    assert ("題庫" in [r[1] for r in rows if r[0] == doctor.FAIL])


def test_doctor_command_runs():
    code, out, _ = qgen("doctor")
    assert code == 0 and "題庫" in out and "Python" in out


def test_review_table_flags_questions_that_need_attention():
    plan = {"answers": [
        {"question_id": "q01", "answer": "Wrennall", "trap": "spelling", "answer_policy": "exact_word", "accepted": []},
        {"question_id": "q02", "answer": "16", "trap": "none", "answer_policy": "exact_word", "accepted": []}]}
    script = {"evidence": [{"question_id": "q01", "turn": "t8", "quote": "It is Wrennall."}]}
    blind = {"answers": [{"question_id": "q01", "answer": "Wrennall", "alternatives": [], "confidence": "high"},
                         {"question_id": "q02", "answer": "17", "alternatives": [], "confidence": "high"}]}
    from qgen.core.answer import matches_answer
    html = review_table_html(plan, script, blind, matches_answer)
    assert "It is Wrennall." in html and "t8" in html
    assert "1 題需要特別看" in html and "盲答對不上" in html and "逐字稿沒登記證據句" in html
