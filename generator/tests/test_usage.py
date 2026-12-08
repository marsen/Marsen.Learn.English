"""出題用量（#295）：claude -p --output-format json 的用量記進 events.jsonl，stats 報一套題組、完整考卷、CSV。"""
import csv
import io
import json
import shlex
import shutil

import pytest

from src.core.events import log_event, read_events
from src.core.meta import prompt_hash
from src.core.usage import calls, exam_sets, format_exam, format_set, tally, to_csv
from src.errors import ProviderError
from src.providers.text import get_text_provider
from src.providers.text.claude_cli import CACHE_ENV, SYSTEM_PROMPT
from src.settings import ai_model, ai_prompt_cache
from src.core.events import logged_generate
from tests.test_auto import cli
from tests.test_run import FIX, plan_response, stamped_fixture

LEAN = ["-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--no-session-persistence", "--system-prompt", SYSTEM_PROMPT, "--model", ai_model()]
TTL = "5m" if ai_prompt_cache() == "5m" else "1h"          # 假 claude 照帶的環境變數分 5 分鐘／1 小時
FAKE_USAGE = {"input": 3, "cache_write": 1000, "cache_read": 2000, "output": 50, "cost_usd": 0.01, "model": "claude-fake-1", "api_seconds": 2.0,
              "cache_write_5m": 1000 if TTL == "5m" else 0, "cache_write_1h": 1000 if TTL == "1h" else 0}
ENV = CACHE_ENV.get(ai_prompt_cache(), {})                  # qgen.toml 的 prompt_cache 帶給 claude 的環境變數


def test_provider_reads_reply_from_result_and_returns_usage(tmp_path, fake):
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    out = get_text_provider("claude")["generate"]("plan", "P", d)
    assert out["data"] == {"ok": True}                               # 從 result 的文字裡照舊取出 JSON（```json 包著也行）
    assert out["event"] == {"usage": FAKE_USAGE, "claude_version": "9.9.9 (Fake Claude)", "claude_args": LEAN, "claude_env": ENV}
    assert len(fake.calls()) == 1                                     # 查版本不算一次呼叫


def test_is_error_and_broken_output_are_reported_with_usage(tmp_path, fake):
    d = tmp_path / "set"
    d.mkdir()
    fake.queue("ISERROR")
    with pytest.raises(ProviderError, match="回報錯誤") as e:
        get_text_provider("claude")["generate"]("plan", "P", d)
    assert e.value.event["usage"]["output"] == 50                    # 失敗也花了 token，一樣帶回去記
    assert (d / "responses" / "plan.failed.txt").read_text() == "出錯了" and not (d / "responses" / "plan.json").exists()
    fake.queue("GARBAGE")
    with pytest.raises(ProviderError, match="不是合法的 JSON") as e:
        get_text_provider("claude")["generate"]("plan", "P", d)
    assert e.value.event["usage"] is not None
    fake.queue("BROKEN")
    with pytest.raises(ProviderError, match="不是合法的 JSON") as e:
        get_text_provider("claude")["generate"]("plan", "P", d)
    assert e.value.event["usage"] is None and "not json at all" in (d / "responses" / "plan.failed.txt").read_text()


def test_existing_response_records_no_usage(tmp_path, fake):
    fake.queue("FAIL")
    d = tmp_path / "set"
    (d / "responses").mkdir(parents=True)
    (d / "responses" / "plan.json").write_text('{"x": 1}')
    assert get_text_provider("claude")["generate"]("plan", "P", d)["event"] == {"usage": None, "reused": True}   # 沿用，和「沒有記錄」分開
    assert fake.calls() == []


def _generates(d):
    return [e for e in read_events(d) if e["step"] == "generate"]


def test_generate_event_has_usage_and_comparison_conditions(tmp_path, fake):
    d = tmp_path / "s1-use-0001"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    fake.queue(plan)
    assert cli("generate", "plan", d, "--text", "claude")[0] == 0
    (e,) = _generates(d)
    assert e["kind"] == "plan" and e["mode"] == "claude" and e["code"] == 0
    assert e["usage"] == FAKE_USAGE and e["prompt_hash"] == prompt_hash("plan", 1)
    assert e["claude_version"] == "9.9.9 (Fake Claude)" and e["claude_args"] == LEAN


def test_failed_call_is_logged_with_usage(tmp_path, fake):
    d = tmp_path / "s1-use-0002"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    fake.queue("GARBAGE")
    assert cli("generate", "plan", d, "--text", "claude")[0] == 1
    (e,) = _generates(d)
    assert e["code"] == 1 and e["usage"]["cost_usd"] == 0.01


def test_manual_mode_and_reused_reply_record_null(tmp_path):
    d = tmp_path / "s1-use-0003"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    assert cli("generate", "plan", d)[0] == 3                        # 手動：等人貼回覆
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    assert cli("generate", "plan", d)[0] == 0                        # 讀人貼的回覆
    ev = _generates(d)
    assert [e["code"] for e in ev] == [3, 0] and all("usage" in e and e["usage"] is None for e in ev)
    code, out, _ = cli("stats", d)
    assert code == 0 and "沒有記錄" in out
    # 等人貼回覆那一行不是一次呼叫：plan 只產生一次，不算重做
    assert tally(calls(d))["steps"]["plan"]["runs"] == 1 and "重做" not in out


def test_reused_reply_is_listed_as_reused_not_as_a_call(tmp_path, fake):
    """#295：自動模式沿用 responses/<kind>.json 沒呼叫 AI，不算次數，報告寫「沿用」，和「沒有記錄」分開。"""
    d = tmp_path / "s1-use-0005"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    fake.queue(plan)
    assert cli("generate", "plan", d, "--text", "claude")[0] == 0
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    assert cli("generate", "plan", d, "--text", "claude", "--force")[0] == 0
    assert len(fake.calls()) == 1
    ev = _generates(d)
    assert ev[1]["reused"] is True and ev[1]["usage"] is None and "reused" not in ev[0]
    r = tally(calls(d))["steps"]["plan"]
    assert r["runs"] == 1 and r["reused"] == 1 and r["recorded"] == 1
    text = format_set(d)
    assert "沿用" in text and "重做" not in text and "沒有記錄" not in text
    rows = list(csv.DictReader(io.StringIO(to_csv([d]))))
    assert [(r["attempt"], r["reused"]) for r in rows] == [("1", ""), ("", "yes")]


def test_retries_are_counted_in_stats_and_csv(tmp_path, fake):
    """驗證沒過自動重寫兩次：script 記三次，看得出哪一步最耗。"""
    d = tmp_path / "s1-use-0004"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    bad = FIX / "set-sample" / "script.json"
    fake.queue(plan, bad, bad, bad)
    assert cli("run", d, "--text", "claude", "--until", "validate")[0] == 1
    t = tally(calls(d))
    assert t["steps"]["plan"]["runs"] == 1 and t["steps"]["script"]["runs"] == 3
    assert t["steps"]["script"]["output"] == 150 and round(t["total"]["cost_usd"], 2) == 0.10      # 0.01 + 0.02 + 0.03 + 0.04
    code, out, _ = cli("stats", d)
    assert code == 0 and "含 2 次重做" in out and "合計" in out and "$0.100" in out and "訂閱方案" in out
    code, out, _ = cli("stats", d, "--csv")
    rows = list(csv.DictReader(io.StringIO(out)))
    assert [(r["kind"], r["attempt"]) for r in rows] == [("plan", "1"), ("script", "1"), ("script", "2"), ("script", "3")]
    assert rows[1]["cache_read"] == "2000" and rows[1]["model"] == "claude-fake-1" and rows[1]["claude_args"] == "-p --output-format json --tools '' --strict-mcp-config --disable-slash-commands --setting-sources '' --no-session-persistence --system-prompt " + shlex.quote(SYSTEM_PROMPT) + " --model " + shlex.quote(ai_model())
    assert not any(e["step"] == "stats" for e in read_events(d))      # 看報告不留記錄
    assert rows[1]["claude_env"] == (" ".join(f"{k}={v}" for k, v in ENV.items()) or "-")             # 帶了哪個快取設定（#311）
    assert rows[1]["cache_write_5m"] == str(FAKE_USAGE["cache_write_5m"]) and rows[1]["cache_write_1h"] == str(FAKE_USAGE["cache_write_1h"])


def _set_with(tmp_path, name, usages):
    d = tmp_path / "sets" / name
    shutil.copytree(stamped_fixture(tmp_path / ("src-" + name)), d)
    for kind, u in usages:
        log_event(d, "generate", 0, 10, kind=kind, mode="claude", usage=u)
    return d


def test_old_events_without_usage_do_not_break(tmp_path):
    d = _set_with(tmp_path, "s1-old-0001", [])
    with open(d / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": "2026-10-01T00:00:00.000Z", "step": "generate", "code": 0, "seconds": 30, "kind": "plan", "mode": "claude"}) + "\n")
    text = format_set(d)
    assert "plan" in text and "沒有記錄" in text
    rows = list(csv.DictReader(io.StringIO(to_csv([d]))))
    assert rows[0]["input"] == "" and rows[0]["seconds"] == "30"
    assert "還沒有呼叫 AI 的記錄" in format_set(_set_with(tmp_path, "s1-old-0002", []))


def test_partly_recorded_step_says_how_many_are_missing(tmp_path):
    d = _set_with(tmp_path, "s1-mix-0001", [("script", FAKE_USAGE), ("script", None)])
    assert "1 次沒有記錄" in format_set(d)


def test_full_exam_lists_each_section_then_total(tmp_path, monkeypatch):
    a = _set_with(tmp_path, "s1-aaa-0001", [("plan", FAKE_USAGE), ("script", FAKE_USAGE)])
    b = _set_with(tmp_path, "s1-bbb-0001", [("plan", {**FAKE_USAGE, "output": 7})])
    work = tmp_path / "exams" / "12345678"
    work.mkdir(parents=True)
    (work / "exam.json").write_text(json.dumps({"set_id": "12345678", "sections": [{"section": 1, "set_dir": str(a)}, {"section": 2, "set_dir": str(b)}]}))
    sets = exam_sets(work)
    text = format_exam(work, sets)
    assert "Section 1：s1-aaa-0001" in text and "Section 2：s1-bbb-0001" in text and "整份考卷合計（2 段）" in text
    total = text.split("整份考卷合計")[1]
    assert "107" in total and "$0.030" in total                         # 50 + 50 + 7；三次各 0.01
    code, out, _ = cli("stats", work, "--csv")
    assert code == 0 and len(out.splitlines()) == 4                    # 標題 + 三次呼叫
    # 成品 set.json：用各段的 source_set_id 到 sets 資料夾找
    monkeypatch.setenv("QG_RESULTS", str(tmp_path))
    out_dir = tmp_path / "out" / "exams" / "x"
    out_dir.mkdir(parents=True)
    (out_dir / "set.json").write_text(json.dumps({"set_id": "x", "sections": [{"ielts_section": 1, "source_set_id": "s1-aaa-0001"}, {"ielts_section": 4, "source_set_id": "s4-gone-0001"}]}))
    text = format_exam(out_dir, exam_sets(out_dir))
    assert "Section 1：s1-aaa-0001" in text and "Section 4：s4-gone-0001" in text and "找不到題組資料夾" in text


def test_full_exam_falls_back_to_local_sets_when_the_recorded_path_is_gone(tmp_path, monkeypatch):
    """#295：考卷在別的 worktree 合成，exam.json 記的絕對路徑不在了，就用本機 sets 資料夾的同名題組。"""
    monkeypatch.setenv("QG_RESULTS", str(tmp_path))
    a = _set_with(tmp_path, "s1-aaa-0001", [("plan", FAKE_USAGE)])
    work = tmp_path / "exams" / "12345678"
    work.mkdir(parents=True)
    gone = tmp_path / "other-worktree" / "results" / "sets"
    (work / "exam.json").write_text(json.dumps({"set_id": "12345678", "sections": [
        {"section": 1, "set_dir": str(gone / "s1-aaa-0001")}, {"section": 4, "set_dir": str(gone / "s4-gone-0001")}]}))
    sets = exam_sets(work)
    assert sets[0] == (1, a) and sets[1] == (4, gone / "s4-gone-0001")       # 本機也沒有的照原路徑，報告寫找不到
    text = format_exam(work, sets)
    assert "$0.010" in text.split("Section 4")[0] and "找不到題組資料夾" in text


def test_not_an_exam(tmp_path):
    assert exam_sets(tmp_path) is None


def test_answer_fix_call_is_logged(tmp_path):
    d = stamped_fixture(tmp_path)
    provider = {"generate": lambda kind, prompt, dir: {"status": "done", "data": {"fixes": []}, "event": {"usage": FAKE_USAGE}}}
    logged_generate(provider, "answer_fix", "P", d, {"text": "claude"})
    (e,) = _generates(d)
    assert e["kind"] == "answer_fix" and e["mode"] == "claude" and e["usage"] == FAKE_USAGE and e["prompt_hash"] == prompt_hash("answer_fix", 1)
