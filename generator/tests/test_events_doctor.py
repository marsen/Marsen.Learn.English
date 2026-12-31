"""事件記錄、統計、doctor。"""
import shutil

from src.content import load_content
from src import doctor
from src.core.events import format_summary, log_event, read_events, summarize

from .test_run import qgen, stamped_fixture


def test_every_step_run_is_logged(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("validate", d)
    qgen("blind", d)
    ev = read_events(d)
    assert [e["step"] for e in ev] == ["validate", "blind-compare"]
    assert ev[0]["code"] == (0 if ev[0]["ok"] else 1) and "block" in ev[0] and "at" in ev[0] and ev[0]["seconds"] >= 0


def test_viewing_commands_are_not_logged(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("status", d)
    qgen("run", d, "--dry-run")
    assert read_events(d) == []


def test_failed_step_is_logged_and_bad_lines_are_skipped(tmp_path):
    d = stamped_fixture(tmp_path)
    qgen("generate", "plan", d, "--text", "nope")        # 不認得的提供者 → 用法錯誤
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


def test_summary_counts_what_happened_after_the_ai_review_blocked(tmp_path):
    """#302：審稿擋下後自動重抽、重寫、到上限停下各幾次，stats 看得到；這些不是步驟，不進步驟表。"""
    sets = tmp_path / "sets"
    d = sets / "s2-fix-0001"
    shutil.copytree(stamped_fixture(tmp_path / "a"), d)
    finding = [{"question_id": "q10", "category": "ambiguity", "fix_in": "questions", "reason": "C overlaps"}]
    log_event(d, "review_redo", 0, 0, redo="plan", findings=finding)
    log_event(d, "review_redo", 0, 0, redo="script", findings=finding)
    log_event(d, "review_redo", 1, 0, redo="stop", limit="script", findings=finding)
    log_event(d, "review_redo", 0, 0, redo="declined", findings=finding)
    s = summarize(sets)
    assert (s["review_replans"], s["review_rewrites"], s["review_stops"], s["review_declined"]) == (1, 1, 1, 1)
    assert "review_redo" not in s["steps"]
    assert "AI 審稿擋下後：重抽 plan 1 次、重寫逐字稿 1 次、到上限停下 1 次、照規則不收 1 次" in format_summary(s)


def test_doctor_reports_missing_optional_tools_as_warnings(tmp_path):
    voices = load_content()["voices"]
    rows = doctor.checks(lambda: {"topics": [1], "recipes": [1, 2], "voices": voices}, tmp_path / "sets", which=lambda n: None, run=lambda *a, **k: (_ for _ in ()).throw(OSError("no python")))
    levels = {label: lv for lv, label, _ in rows}
    assert levels["題庫"] == doctor.OK and levels["results/sets"] == doctor.OK
    assert levels["claude 指令"] == doctor.WARN and levels["ffmpeg"] == doctor.WARN and levels["Kokoro 套件"] == doctor.WARN and levels["混用模型環境"] == doctor.WARN
    assert doctor.FAIL not in levels.values()


def test_doctor_fails_when_content_is_unreadable(tmp_path):
    def broken():
        raise FileNotFoundError("data/topics")
    rows = doctor.checks(broken, tmp_path / "sets", which=lambda n: "x")
    assert ("題庫" in [r[1] for r in rows if r[0] == doctor.FAIL])


def test_doctor_command_runs():
    code, out, _ = qgen("doctor")
    assert code == 0 and "題庫" in out and "Python" in out


def test_doctor_fails_when_a_voice_category_is_empty(tmp_path):
    """每一類（口音 × 性別 × 年齡）至少要有一個能念對話、一個能拼字的聲音。"""
    voices = load_content()["voices"]
    gone = dict(voices, voices=[v for v in voices["voices"] if not (v["accent"] == "en-GB" and v["gender"] == "f" and v["age"] == "old")])
    rows = {label: (lv, msg) for lv, label, msg in doctor.checks(lambda: {"topics": [1], "recipes": [1], "voices": gone}, tmp_path / "sets", which=lambda n: "x")}
    assert rows["聲音名單"][0] == doctor.FAIL and "older woman, British English" in rows["聲音名單"][1]
    rows = {label: lv for lv, label, _ in doctor.checks(lambda: {"topics": [1], "recipes": [1], "voices": voices}, tmp_path / "sets", which=lambda n: "x")}
    assert rows["聲音名單"] != doctor.FAIL
