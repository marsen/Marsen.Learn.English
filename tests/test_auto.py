"""自動模式（text=claude）：用假的 claude 驗證呼叫方式、取 JSON、失敗處理、驗證沒過的自動重寫。"""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from src.errors import ProviderError
from src.providers.text import get_text_provider
from src.providers.text.claude_cli import extract_json
from tests.test_run import FIX, ROOT, plan_response

FAKE = Path(__file__).resolve().parent / "fake_claude.py"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir()
    exe.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE} \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"

    class Fake:
        def queue(self, *items):
            monkeypatch.setenv("FAKE_QUEUE", json.dumps([str(i) for i in items]))
            monkeypatch.setenv("FAKE_STATE", str(tmp_path / "state"))
            (tmp_path / "state").unlink(missing_ok=True)

        def calls(self):
            return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    monkeypatch.setenv("QG_CLAUDE_BIN", str(exe))
    monkeypatch.setenv("FAKE_LOG", str(log))
    return Fake()


def cli(*args):
    p = subprocess.run([sys.executable, "-m", "src", *map(str, args)], cwd=ROOT, capture_output=True, text=True, env=os.environ.copy())
    return p.returncode, p.stdout, p.stderr


def test_extract_json_variants():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('好的：\n```json\n{"a": 1}\n```\n以上') == {"a": 1}
    assert extract_json('前言 {"a": {"b": 2}} 後語') == {"a": {"b": 2}}
    assert extract_json("沒有 json") is None
    assert extract_json("42") is None


def test_provider_calls_claude_in_empty_dir_and_saves_response(tmp_path, fake):
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    out = get_text_provider("claude", model="sonnet")["generate"]("plan", "PROMPT", d)
    assert out["status"] == "done" and out["data"] == {"ok": True} and out["model"] == "sonnet"
    assert json.loads((d / "responses" / "plan.json").read_text()) == {"ok": True}
    (call,) = fake.calls()
    assert call["prompt"] == "PROMPT" and call["args"] == ["-p", "--model", "sonnet"]
    assert call["cwd_files"] == [] and not str(ROOT) in call["cwd"]       # 空的暫存資料夾，看不到專案檔案


def test_existing_response_is_used_without_calling(tmp_path, fake):
    fake.queue("FAIL")
    d = tmp_path / "set"
    (d / "responses").mkdir(parents=True)
    (d / "responses" / "plan.json").write_text('{"x": 1}')
    assert get_text_provider("claude")["generate"]("plan", "P", d)["data"] == {"x": 1}
    assert fake.calls() == []


def test_failures_are_reported_not_applied(tmp_path, fake):
    d = tmp_path / "set"
    d.mkdir()
    fake.queue("GARBAGE")
    with pytest.raises(ProviderError, match="不是合法的 JSON"):
        get_text_provider("claude")["generate"]("plan", "P", d)
    assert (d / "responses" / "plan.failed.txt").exists() and not (d / "responses" / "plan.json").exists()
    fake.queue("FAIL")
    with pytest.raises(ProviderError, match="結束碼 7"):
        get_text_provider("claude")["generate"]("plan", "P", d)


def test_missing_claude_gives_clear_message(tmp_path, monkeypatch):
    monkeypatch.setenv("QG_CLAUDE_BIN", str(tmp_path / "nope"))
    monkeypatch.setenv("PATH", "")
    with pytest.raises(ProviderError, match="找不到 claude"):
        get_text_provider("claude")["generate"]("plan", "P", tmp_path)
    code, _, err = cli("generate", "plan", tmp_path, "--text", "nope")
    assert code in (1, 2)


def test_run_auto_plan_then_script_retries_then_stops(tmp_path, fake):
    d = tmp_path / "s1-auto-0001"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    bad_script = FIX / "set-sample" / "script.json"            # 和這次抽到的題目對不上 → 驗證一定不過
    fake.queue(plan, bad_script, bad_script, bad_script)
    code, out, err = cli("run", d, "--text", "claude", "--until", "validate")
    assert code == 1
    assert err.count("驗證沒過，自動重寫") == 2 and "已重寫 2 次仍未通過驗證" in err      # 最多重寫 2 次就停
    calls = fake.calls()
    assert len(calls) == 4                                      # plan 1 次 + script 3 次（1 原始 + 2 重寫）
    assert "rejected by the automatic checker" in calls[2]["prompt"] and "Problems:" in calls[2]["prompt"]
    assert "automatic checker" not in calls[1]["prompt"]                 # 第一次還沒有回饋
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"]["script"] == 2
    assert meta["stages"]["plan"]["mode"] == "claude" and meta["stages"]["plan"]["model"].startswith("claude-cli")
    assert len(list((d / "responses").glob("script.*.bak.json"))) == 2
    assert set(meta["applied"]) == {"plan", "script"} and not (d / ".qgen").exists()      # 「已套用」記在 meta.json，不另開隱藏資料夾
    # 再跑一次不會繼續燒額度
    n = len(fake.calls())
    code, _, err = cli("run", d, "--text", "claude", "--until", "validate")
    assert code == 1 and len(fake.calls()) == n


def test_run_auto_replans_when_wrong_value_is_missing(tmp_path, fake):
    d = tmp_path / "s1-auto-0003"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    good = plan_response(d)
    bad = json.loads(json.dumps(good))
    for v in bad["values"]:
        v.pop("wrong_value", None)                               # AI 只寫在 note，沒填 wrong_value
    assert bad != good                                           # 這個種子抽到的題目有要 wrong_value 的陷阱
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    (tmp_path / "good.json").write_text(json.dumps(good))
    fake.queue(tmp_path / "bad.json", tmp_path / "good.json")
    code, _, err = cli("run", d, "--text", "claude", "--until", "plan")
    assert code == 0 and "沒填 wrong_value，自動重寫（第 1 次）" in err
    calls = fake.calls()
    assert len(calls) == 2 and "wrong_value" in calls[1]["prompt"].split("automatic checker")[1]
    assert json.loads((d / "plan.json").read_text())["answers"] and not (d / "prompts" / "plan.feedback.md").exists()


def test_run_auto_replan_stops_after_max_retries(tmp_path, fake):
    d = tmp_path / "s1-auto-0004"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    bad = plan_response(d)
    for v in bad["values"]:
        v.pop("wrong_value", None)
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    fake.queue(*[tmp_path / "bad.json"] * 3)
    code, _, err = cli("run", d, "--text", "claude", "--until", "plan")
    assert code == 1 and "已重寫 2 次仍沒填 wrong_value" in err
    assert len(fake.calls()) == 3 and not (d / "plan.json").exists()


def test_manual_mode_unchanged_by_text_flag(tmp_path, fake):
    d = tmp_path / "s1-auto-0002"
    fake.queue("FAIL")
    code, _, err = cli("run", d, "--seed", "7", "--until", "plan")
    assert code == 3 and fake.calls() == []                      # 沒加 --text，不會碰 claude
