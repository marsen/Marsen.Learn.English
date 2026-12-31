"""自動模式（text=claude）：用假的 claude 驗證呼叫方式、取 JSON、失敗處理、驗證沒過的自動重寫。"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from src import orchestrator
from src.core.report import gate_findings
from src.errors import ProviderError
from src.providers.text import get_text_provider
from src.providers.text.claude_cli import SYSTEM_PROMPT, extract_json
from src import settings
from src.settings import ai_model
from src.steps.answer_fix import Fixed
from tests.test_run import FIX, ROOT, plan_response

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
    assert call["prompt"] == "PROMPT" and call["args"] == ["-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--no-session-persistence", "--system-prompt", SYSTEM_PROMPT, "--model", "sonnet"]
    assert call["cwd_files"] == [] and not str(ROOT) in call["cwd"]       # 空的暫存資料夾，看不到專案檔案


def test_claude_is_called_without_unused_tools_and_settings(tmp_path, fake):
    """#298：只要 AI 回一段 JSON，關掉內建工具、MCP、slash 指令、使用者／專案設定，省每次呼叫的固定開銷。"""
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    get_text_provider("claude")["generate"]("plan", "PROMPT", d)
    (call,) = fake.calls()
    args = call["args"]
    assert args == ["-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--no-session-persistence",
                    "--system-prompt", SYSTEM_PROMPT, "--model", ai_model()]
    assert args[args.index("--tools") + 1] == "" and args[args.index("--setting-sources") + 1] == ""   # 空字串：一個都不要
    assert "--no-session-persistence" in args                         # #311：不把出題的對話存到 ~/.claude/projects/


def test_claude_system_prompt_is_replaced_with_a_short_one(tmp_path, fake):
    """#308：換掉 Claude Code 自己的系統提示（出題用不到），只留「照 user 訊息做、只回一個 JSON」；出題規則照樣在 user 訊息。"""
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    get_text_provider("claude")["generate"]("plan", "PROMPT", d)
    (call,) = fake.calls()
    args = call["args"]
    assert args.count("--system-prompt") == 1 and args[args.index("--system-prompt") + 1] == SYSTEM_PROMPT
    assert "JSON" in SYSTEM_PROMPT and len(SYSTEM_PROMPT) < 400
    assert call["prompt"] == "PROMPT"                                  # 指示照樣整份從 user 訊息送


def test_model_comes_from_qgen_toml_and_command_line_overrides(tmp_path, fake):
    """不讀 Claude Code 設定檔，模型由 qgen.toml 決定，每次都帶 --model；指令列的 --model 優先。"""
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f, f)
    for i, (model, expected) in enumerate([(None, ai_model()), ("sonnet", "sonnet")]):
        d = tmp_path / f"set{i}"
        d.mkdir()
        out = get_text_provider("claude", model=model)["generate"]("plan", "PROMPT", d)
        assert out["model"] == expected                                    # 指紋鏈記的就是這次帶的模型
        args = fake.calls()[i]["args"]
        assert args.count("--model") == 1 and args[args.index("--model") + 1] == expected


def test_missing_qgen_toml_stops_claude_mode(tmp_path, fake, monkeypatch):
    """qgen.toml 不在：建立 claude 提供者時就報錯，不猜預設模型，也不呼叫 claude。"""
    fake.queue("FAIL")
    monkeypatch.setattr(settings, "CONFIG_FILE", tmp_path / "nothing" / "qgen.toml")
    with pytest.raises(settings.ConfigError, match="qgen.toml"):
        get_text_provider("claude")
    assert fake.calls() == []


@pytest.mark.parametrize("value, expected", [("5m", {"CLAUDE_CODE_PROMPT_CACHE_TTL": "5m"}), ("1h", {"CLAUDE_CODE_PROMPT_CACHE_TTL": "1h"}),
                                             ("off", {"DISABLE_PROMPT_CACHING": "1"}), (None, None)])
def test_prompt_cache_from_qgen_toml_is_passed_as_env(tmp_path, fake, monkeypatch, value, expected):
    """#311：claude 沒有快取參數，qgen.toml 的 prompt_cache 用環境變數帶；有設定時拿掉繼承來的其他快取變數，只留這一個。
    沒設定就照原樣繼承（不動）。帶了哪個記在事件的 claude_env，參數不變。"""
    cfg = tmp_path / "qgen.toml"
    cfg.write_text('[ai]\nmodel = "opus"\n' + (f'prompt_cache = "{value}"\n' if value else ""), encoding="utf-8")
    monkeypatch.setattr(settings, "CONFIG_FILE", cfg)
    monkeypatch.setenv("FORCE_PROMPT_CACHING_5M", "1")                # 外面環境本來有的，優先順序比 CLAUDE_CODE_PROMPT_CACHE_TTL 高
    monkeypatch.setenv("DISABLE_PROMPT_CACHING_OPUS", "1")
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    out = get_text_provider("claude")["generate"]("plan", "PROMPT", d)
    (call,) = fake.calls()
    if expected is None:
        assert call["env"] == {k: v for k, v in os.environ.items() if "PROMPT_CACH" in k} and out["event"]["claude_env"] == {}
        assert call["env"]["FORCE_PROMPT_CACHING_5M"] == "1"
    else:
        assert call["env"] == expected and out["event"]["claude_env"] == expected
    assert "--model" in call["args"] and not any("cach" in a.lower() for a in call["args"])
    assert os.environ["FORCE_PROMPT_CACHING_5M"] == "1"               # 只改給 claude 的那份，不改自己的環境


def test_each_step_gets_its_own_model_and_effort(tmp_path, fake, monkeypatch):
    """#308：每次呼叫帶這一步的 --model、--effort；沒設的步驟用 [ai]；effort 沒設就不帶。"""
    cfg = tmp_path / "qgen.toml"
    cfg.write_text('[ai]\nmodel = "opus"\n\n[ai.steps.blind]\nmodel = "claude-sonnet-5-5"\neffort = "low"\n\n[ai.steps.script]\neffort = "low"\n', encoding="utf-8")
    monkeypatch.setattr(settings, "CONFIG_FILE", cfg)
    d = tmp_path / "set"
    d.mkdir()
    provider = get_text_provider("claude")
    for kind in ("plan", "script", "blind"):
        f = tmp_path / f"{kind}.json"
        f.write_text('{"ok": true}')
        fake.queue(f)
        out = provider["generate"](kind, "PROMPT", d)
        assert out["model"] == {"plan": "opus", "script": "opus", "blind": "claude-sonnet-5-5"}[kind]
    plan, script, blind = (c["args"] for c in fake.calls())
    assert plan[-2:] == ["--model", "opus"] and "--effort" not in plan
    assert script[-4:] == ["--model", "opus", "--effort", "low"]
    assert blind[-4:] == ["--model", "claude-sonnet-5-5", "--effort", "low"]


def test_command_line_model_overrides_every_step(tmp_path, fake, monkeypatch):
    """指令列 --model 蓋過所有步驟的 model（effort 照設定）。"""
    cfg = tmp_path / "qgen.toml"
    cfg.write_text('[ai]\nmodel = "opus"\n\n[ai.steps.blind]\nmodel = "haiku"\neffort = "low"\n', encoding="utf-8")
    monkeypatch.setattr(settings, "CONFIG_FILE", cfg)
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    get_text_provider("claude", model="sonnet")["generate"]("blind", "PROMPT", d)
    (call,) = fake.calls()
    assert call["args"][-4:] == ["--model", "sonnet", "--effort", "low"] and call["args"].count("--model") == 1


def test_bad_step_settings_stop_claude_mode(tmp_path, fake, monkeypatch):
    fake.queue("FAIL")
    cfg = tmp_path / "qgen.toml"
    cfg.write_text('[ai]\nmodel = "opus"\n\n[ai.steps.script]\neffort = "lowest"\n', encoding="utf-8")
    monkeypatch.setattr(settings, "CONFIG_FILE", cfg)
    with pytest.raises(settings.ConfigError, match="effort"):
        get_text_provider("claude")
    assert fake.calls() == []


def test_bad_prompt_cache_stops_claude_mode(tmp_path, fake, monkeypatch):
    fake.queue("FAIL")
    cfg = tmp_path / "qgen.toml"
    cfg.write_text('[ai]\nmodel = "opus"\nprompt_cache = "10m"\n', encoding="utf-8")
    monkeypatch.setattr(settings, "CONFIG_FILE", cfg)
    with pytest.raises(settings.ConfigError, match="prompt_cache"):
        get_text_provider("claude")
    assert fake.calls() == []


def test_claude_runs_in_the_same_empty_dir_every_time(tmp_path, fake, monkeypatch):
    """#311：系統提示裡有工作目錄，每次同一個空資料夾，系統提示才讀得到快取；資料夾裡有東西就改用一次性的暫存資料夾。"""
    from src.providers.text import claude_cli
    fixed = tmp_path / "empty-cwd"
    monkeypatch.setattr(claude_cli, "EMPTY_CWD", fixed)
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    gen = get_text_provider("claude")["generate"]
    for i in range(2):
        d = tmp_path / f"set{i}"
        d.mkdir()
        gen("plan", "PROMPT", d)
    a, b = fake.calls()
    assert a["cwd"] == b["cwd"] == str(fixed) and a["cwd_files"] == b["cwd_files"] == []
    (fixed / "answer.txt").write_text("leak")                          # 有人放了東西：不用它
    d = tmp_path / "set2"
    d.mkdir()
    gen("plan", "PROMPT", d)
    c = fake.calls()[2]
    assert c["cwd"] != str(fixed) and c["cwd_files"] == []


@pytest.mark.parametrize("case", ["symlink", "group_writable", "other_writable", "not_owner"])
def test_fixed_empty_dir_must_be_safe(tmp_path, fake, monkeypatch, case):
    """固定資料夾是 symlink、群組／其他人可寫、擁有者不是自己：都不用，改用一次性的暫存資料夾。"""
    from src.providers.text import claude_cli
    fixed = tmp_path / "empty-cwd"
    if case == "symlink":
        real = tmp_path / "elsewhere"
        real.mkdir(mode=0o700)
        fixed.symlink_to(real)
    else:
        fixed.mkdir(mode=0o700)
        if case == "group_writable":
            fixed.chmod(0o770)
        elif case == "other_writable":
            fixed.chmod(0o703)
        else:
            monkeypatch.setattr(claude_cli.os, "getuid", lambda: os.stat(fixed).st_uid + 1)
    monkeypatch.setattr(claude_cli, "EMPTY_CWD", fixed)
    f = tmp_path / "r.json"
    f.write_text('{"ok": true}')
    fake.queue(f)
    d = tmp_path / "set"
    d.mkdir()
    get_text_provider("claude")["generate"]("plan", "PROMPT", d)
    (call,) = fake.calls()
    assert call["cwd"] not in (str(fixed), str(fixed.resolve())) and call["cwd_files"] == []


def test_fake_claude_rejects_unknown_option(tmp_path, fake):
    """假的 claude 跟真的一樣，參數打錯就失敗，所以上面那條測試擋得到參數名稱寫錯。"""
    fake.queue("GARBAGE")
    p = subprocess.run([sys.executable, str(ROOT / "tests" / "fake_claude.py"), "-p", "--no-such-flag"], input="x", capture_output=True, text=True)
    assert p.returncode == 2 and "unknown option" in p.stderr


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
    assert meta["stages"]["plan"]["mode"] == "claude" and meta["stages"]["plan"]["model"] == ai_model()          # 指紋鏈記 qgen.toml 的模型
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
        v.pop("wrong_value", None)                               # AI 沒填 wrong_value
    assert bad != good                                           # 這個種子抽到的題目有要 wrong_value 的陷阱
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    (tmp_path / "good.json").write_text(json.dumps(good))
    fake.queue(tmp_path / "bad.json", tmp_path / "good.json")
    code, _, err = cli("run", d, "--text", "claude", "--until", "plan")
    assert code == 0 and "自動重寫（第 1 次）" in err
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
    assert code == 1 and "已重寫 2 次還是有問題" in err
    assert len(fake.calls()) == 3 and not (d / "plan.json").exists()


def test_manual_mode_unchanged_by_text_flag(tmp_path, fake):
    d = tmp_path / "s1-auto-0002"
    fake.queue("FAIL")
    code, _, err = cli("run", d, "--seed", "7", "--until", "plan")
    assert code == 3 and fake.calls() == []                      # 沒加 --text，不會碰 claude


GATE = [{"question_id": "q01", "category": "ambiguity", "severity": "warn", "message": "two answers fit", "suggestion": "say it once"}]


@pytest.fixture
def gate(tmp_path, monkeypatch):
    """關卡的前後步驟換成假的，只測它怎麼決定：記下重寫時的回饋內容和接著要跑的步驟。"""
    d = tmp_path / "set"
    (d / "prompts").mkdir(parents=True)
    (d / "script.json").write_text('{"old": true}')
    (d / "responses").mkdir()
    (d / "responses" / "plan.json").write_text('{"old plan": true}')
    seen = {"prompts": [], "plan_prompts": [], "stages": [], "located": []}

    def fake_generate(step, ctx):
        kind = ctx["args"][0]
        seen["prompts" if kind == "script" else "plan_prompts"].append((d / "prompts" / f"{kind}.feedback.md").read_text(encoding="utf-8"))
        return seen.get("plan_code", 0) if kind == "plan" else 0

    def fake_stages(set_dir, content, frm, until, flags, out):
        seen["stages"].append((frm, until, flags))
        return 0

    monkeypatch.setattr(orchestrator, "build_report", lambda d, content: {"gate": gate_findings({"findings": seen.get("gate", GATE)}, seen.get("declined", [])), "declined": seen.get("declined")})
    monkeypatch.setattr(orchestrator, "run_step", fake_generate)
    monkeypatch.setattr(orchestrator, "run_stages", fake_stages)
    def fake_fix(d, gate, flags, out, add=True, can_rewrite=True, extra=(), add_extra=True):
        seen.setdefault("fix_add", []).append(add)
        ruled = [{"question_id": f["question_id"], "category": f["category"], "message": f["message"], "forms": ["the far end hotel"], "why": "超過字數上限（2 字）", "whole": True} for f in seen.get("ruled", [])]
        talk = seen.get("talk", [f for f in gate if f not in seen.get("ruled", [])])
        return Fixed(talk, ruled, [], {"gate"} if add and not talk and not ruled else set())
    monkeypatch.setattr(orchestrator, "fix_answers", fake_fix)
    monkeypatch.setattr(orchestrator, "record_declined", lambda d, entries: seen.setdefault("declined", []).extend(entries))
    monkeypatch.setattr(orchestrator, "_announce_report", lambda d, content, out: None)
    monkeypatch.setattr(orchestrator, "_is_choice_set", lambda d: seen.get("choice", False))

    def fake_locate(d, gate, flags, out):
        seen["located"].append(gate)
        return [{"finding": f, "fix_in": seen.get("sides", {}).get(f.get("question_id"), "transcript"), "reason": "because"} for f in gate]
    monkeypatch.setattr(orchestrator, "locate_choice", fake_locate)
    return d, seen


def test_gate_rewrites_once_with_the_problems_then_reviews_again(gate):
    d, seen = gate
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lines.append) == 0
    assert "AI 審稿報出 1 個對話問題，重寫對話" in "\n".join(lines)
    (prompt,) = seen["prompts"]
    assert "two answers fit" in prompt and "say it once" in prompt and "Keep every answer" in prompt and '{"old": true}' in prompt
    assert not (d / "prompts" / "script.feedback.md").exists()
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("validate", "ai_review") and flags["force"] is True and flags["review-rewritten"] is True


def test_gate_only_reviews_again_when_the_answers_were_fixed(gate):
    d, seen = gate
    seen["talk"] = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0
    assert seen["prompts"] == []                                 # 沒重寫對話
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("ai_review", "ai_review") and flags["review-rewritten"] is True


def test_gate_can_still_fix_answers_after_the_rewrite(gate):
    d, seen = gate
    seen["talk"] = []
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-rewritten": True}, lambda m: None) == 0
    assert seen["prompts"] == []
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("ai_review", "ai_review") and flags["review-final"] is True


def test_gate_stops_for_good_after_the_last_review(gate):
    d, seen = gate
    seen["talk"] = []
    flags = {"text": "claude", "review-rewritten": True, "review-final": True}
    assert orchestrator._review_gate(d, {}, flags, lambda m: None) == 1
    assert seen["stages"] == []


def test_gate_stops_after_the_rewrite(gate):
    d, seen = gate
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-rewritten": True}, lines.append) == 1
    text = "\n".join(lines)
    assert "自動處理後 AI 審稿還是有問題" in text and "two answers fit" in text and "accept" in text
    assert seen["prompts"] == [] and seen["stages"] == []


def test_gate_manual_mode_stops_without_rewriting(gate):
    d, seen = gate
    assert orchestrator._review_gate(d, {}, {}, lambda m: None) == 1
    assert seen["prompts"] == []


def test_gate_lets_clean_review_through(gate):
    d, seen = gate
    seen["gate"] = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0
    assert seen["prompts"] == []


# ---- #309、#421：照規則不收的寫法不重審、不重寫，直接放行 ----

def _redo_events(d):
    return [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if '"review_redo"' in x]


def test_gate_lets_declined_findings_through(gate):
    d, seen = gate
    (d / "meta.json").write_text("{}")                           # 有 meta.json 才記 events.jsonl
    seen["ruled"] = GATE
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lines.append) == 0
    assert seen["stages"] == [] and seen["prompts"] == []        # 不重審、不重寫對話
    assert [x["forms"] for x in seen["declined"]] == [["the far end hotel"]]
    (e,) = _redo_events(d)
    assert e["redo"] == "declined" and e["findings"][0]["fix_in"] == "declined" and "停下" not in "\n".join(lines)


def test_gate_declined_on_the_last_review_still_passes(gate):
    d, seen = gate
    seen["ruled"] = GATE
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-rewritten": True, "review-final": True}, lambda m: None) == 0
    assert seen["fix_add"] == [False] and seen["stages"] == []


def test_gate_declined_with_a_talk_problem_still_rewrites(gate):
    d, seen = gate
    talk = {**GATE[0], "question_id": "q02"}
    seen.update(gate=[*GATE, talk], ruled=GATE)
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0
    assert len(seen["prompts"]) == 1
    (prompt,) = seen["prompts"]
    assert "q02" in prompt and "q01" not in prompt


# ---- #302：選擇題被擋下，選項的問題退回 plan 重抽、稿子的問題重寫，各 1 次 ----

OPTION = {"question_id": "q10", "category": "ambiguity", "severity": "warn", "message": "unused option C is too close", "suggestion": "replace C"}


def choice_gate(gate, sides=None, gate_findings=None):
    d, seen = gate
    seen.update(choice=True, sides=sides or {}, gate=gate_findings or [OPTION, *GATE])
    return d, seen


def test_choice_problem_in_the_options_goes_back_to_plan(gate):
    d, seen = choice_gate(gate, {"q10": "questions"})
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lines.append) == 0
    text = "\n".join(lines)
    assert "退回 plan 重抽" in text and "q10" in text
    (prompt,) = seen["plan_prompts"]
    for word in ("unused option C is too close", "replace C", "two answers fit", "say it once", '{"old plan": true}'):
        assert word in prompt                                            # 兩邊的意見都附上，連同上一次的 plan 回覆
    assert seen["prompts"] == []                                          # 沒有另外重寫稿子
    assert not (d / "prompts" / "plan.feedback.md").exists()
    assert list((d / "responses").glob("plan.*.bak.json"))                # 舊回覆改名留著
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("paper", "ai_review") and flags["force"] is True and flags["review-replans"] == 1
    assert flags.get("review-rewrites", 0) == 0


def test_choice_problem_in_the_talk_rewrites_the_talk_once(gate):
    d, seen = choice_gate(gate)
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0
    assert seen["plan_prompts"] == [] and len(seen["prompts"]) == 1
    assert "Keep every answer" in seen["prompts"][0] and "unused option C is too close" in seen["prompts"][0]
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("validate", "ai_review") and flags["review-rewrites"] == 1


def test_choice_talk_can_still_be_rewritten_after_a_replan(gate):
    d, seen = choice_gate(gate)
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-replans": 1}, lambda m: None) == 0
    ((frm, until, flags),) = seen["stages"]
    assert (frm, until) == ("validate", "ai_review") and flags["review-rewrites"] == 1 and flags["review-replans"] == 1


def test_choice_options_still_wrong_after_the_replan_stop_without_rewriting(gate):
    d, seen = choice_gate(gate, {"q10": "questions"})
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-replans": 1}, lines.append) == 1
    text = "\n".join(lines)
    assert "已重抽 1 次" in text and "--from plan --force" in text and "accept" in text
    assert seen["plan_prompts"] == [] and seen["prompts"] == [] and seen["stages"] == []


def test_choice_talk_still_wrong_after_the_rewrite_stops(gate):
    d, seen = choice_gate(gate)
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-rewrites": 1}, lines.append) == 1
    assert "已重寫 1 次" in "\n".join(lines) and seen["prompts"] == [] and seen["stages"] == []


def test_choice_with_no_redo_left_stops_without_asking_the_ai(gate):
    d, seen = choice_gate(gate)
    assert orchestrator._review_gate(d, {}, {"text": "claude", "review-replans": 1, "review-rewrites": 1}, lambda m: None) == 1
    assert seen["located"] == [] and seen["stages"] == []


def test_choice_manual_mode_stops_without_asking(gate):
    d, seen = choice_gate(gate)
    assert orchestrator._review_gate(d, {}, {}, lambda m: None) == 1
    assert seen["located"] == [] and seen["stages"] == []


def test_choice_locating_failure_stops(gate, monkeypatch):
    d, seen = choice_gate(gate)

    def broken(*a):
        raise ProviderError("claude 失敗")
    monkeypatch.setattr(orchestrator, "locate_choice", broken)
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lines.append) == 1
    assert "判斷問題在哪一邊時失敗" in "\n".join(lines) and seen["stages"] == []


def test_choice_failed_replan_stops_and_keeps_counting_nothing(gate):
    d, seen = choice_gate(gate, {"q10": "questions"})
    seen["plan_code"] = 2
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 2
    assert seen["stages"] == []
    assert not (d / "prompts" / "plan.feedback.md").exists()           # 重抽失敗也不留審稿回饋，之後直接 generate plan 不會帶上（review 可選 1）


def test_redo_and_stop_are_logged_with_their_reasons(gate):
    from src.core.events import read_events
    d, seen = choice_gate(gate, {"q10": "questions"})
    (d / "meta.json").write_text(json.dumps({"set_id": "set", "retries": {"plan": 0, "script": 0}, "stages": {}}))
    orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None)
    orchestrator._review_gate(d, {}, {"text": "claude", "review-replans": 1}, lambda m: None)
    redo = [e for e in read_events(d) if e["step"] == "review_redo"]
    assert [(e["redo"], e["code"]) for e in redo] == [("plan", 0), ("stop", 1)]
    assert redo[0]["findings"][0] == {"question_id": "q10", "category": "ambiguity", "fix_in": "questions", "reason": "because"}
    assert redo[1]["limit"] == "plan"
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"]["plan"] == 1 and meta["review_rewrites"]["plan"] == 1     # 重抽算一次重寫，不佔驗證沒過的額度


def test_fill_in_rewrite_is_logged_too(gate):
    from src.core.events import read_events
    d, seen = gate
    (d / "meta.json").write_text(json.dumps({"set_id": "set", "retries": {"plan": 0, "script": 0}, "stages": {}}))
    orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None)
    (e,) = [e for e in read_events(d) if e["step"] == "review_redo"]
    assert e["redo"] == "script" and e["findings"][0]["fix_in"] == "transcript"


@pytest.mark.parametrize("flags, limit", [
    ({"text": "claude", "review-rewritten": True}, "script"),                         # 重寫過還有對話問題
    ({"text": "claude", "review-rewritten": True, "review-final": True}, "all"),     # 補完答案的最後一次審稿
])
def test_fill_in_stop_at_the_limit_is_logged(gate, flags, limit):
    """#302 review 建議 2：填空題到上限停下也記一行，stats 的「到上限停下」兩種題組口徑一致。"""
    from src.core.events import read_events
    d, seen = gate
    (d / "meta.json").write_text(json.dumps({"set_id": "set", "retries": {"plan": 0, "script": 0}, "stages": {}}))
    assert orchestrator._review_gate(d, {}, flags, lambda m: None) == 1
    (e,) = [e for e in read_events(d) if e["step"] == "review_redo"]
    assert (e["redo"], e["code"], e["limit"]) == ("stop", 1, limit) and e["findings"][0]["question_id"] == "q01"


def test_manual_mode_stop_is_not_a_limit_and_is_not_logged(gate):
    from src.core.events import read_events
    d, seen = gate
    (d / "meta.json").write_text(json.dumps({"set_id": "set", "retries": {"plan": 0, "script": 0}, "stages": {}}))
    orchestrator._review_gate(d, {}, {}, lambda m: None)
    assert [e for e in read_events(d) if e["step"] == "review_redo"] == []


def test_force_drops_old_feedback(tmp_path, fake):
    d = tmp_path / "s1-auto-0009"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    (d / "prompts").mkdir(exist_ok=True)
    (d / "prompts" / "plan.feedback.md").write_text("OLD FEEDBACK")
    good = tmp_path / "plan.json"
    good.write_text(json.dumps(plan_response(d)))
    fake.queue(good)
    assert cli("run", d, "--text", "claude", "--from", "plan", "--until", "plan", "--force")[0] == 0
    assert "OLD FEEDBACK" not in fake.calls()[0]["prompt"]


def test_script_feedback_stays_when_rewrite_fails(tmp_path, fake):
    d = tmp_path / "s1-auto-0010"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    fake.queue(plan, FIX / "set-sample" / "script.json", "FAIL")
    assert cli("run", d, "--text", "claude", "--until", "validate")[0] != 0
    assert (d / "prompts" / "script.feedback.md").exists()             # 重寫失敗：還留著



def test_gate_rewrite_counts_as_a_script_retry(gate):
    d, seen = gate
    (d / "meta.json").write_text(json.dumps({"retries": {"plan": 0, "script": 0}, "stages": {}}))
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"] == {"plan": 0, "script": 1}
    from src.core.meta import retry_allowed                     # 驗證沒過的重寫上限不扣審稿那次
    meta["stages"] = {"script": {"hash": "h"}, "validate": {"ok": False, "from": {"script": "h"}}}
    meta["retries"]["script"] = 2
    assert retry_allowed(meta, "script") and not retry_allowed({**meta, "review_rewrites": {}}, "script")


def test_force_redo_resets_retries_of_redone_steps_only(tmp_path, fake):
    """#297：run --from … --force 重做時，重做的那一步重寫次數歸零；沒重做的步驟不變。"""
    d = tmp_path / "s1-auto-0297"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    bad_script = FIX / "set-sample" / "script.json"            # 驗證一定不過
    fake.queue(plan, bad_script, bad_script, bad_script)
    assert cli("run", d, "--text", "claude", "--until", "validate")[0] == 1
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"]["script"] == 2
    meta["retries"]["plan"] = 1                                 # 前面的步驟有次數，重做 script 不能動到它
    meta["review_rewrites"] = {"script": 1}
    (d / "meta.json").write_text(json.dumps(meta))
    n = len(fake.calls())
    fake.queue(bad_script, bad_script, bad_script)
    code, _, err = cli("run", d, "--text", "claude", "--from", "script", "--until", "validate", "--force")
    assert code == 1
    assert err.count("驗證沒過，自動重寫") == 2                 # 次數歸零：又能自動重寫 2 次
    assert "自動重寫（第 1 次）" in err
    assert len(fake.calls()) == n + 3                           # 重做 1 次 + 自動重寫 2 次
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"] == {"plan": 1, "script": 2}
    assert (meta.get("review_rewrites") or {}).get("script", 0) == 0


def test_manual_force_redo_then_apply_keeps_retries_at_zero(tmp_path):
    """#297：手動模式 --force 重做後，貼上新稿再 run 套用，重寫次數還是 0（重做不算重寫）。"""
    d = tmp_path / "s1-man-0297"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    assert cli("run", d, "--until", "plan")[0] == 0
    bad = FIX / "set-sample" / "script.json"                   # 驗證一定不過
    shutil.copy(bad, d / "responses" / "script.json")
    assert cli("run", d, "--until", "validate")[0] == 1
    assert cli("run", d, "--from", "script", "--until", "script", "--force")[0] == 3     # 等人貼新稿
    assert json.loads((d / "meta.json").read_text())["retries"]["script"] == 0
    j = json.loads(bad.read_text())
    j["turns"][0]["text"] += " Okay."
    (d / "responses" / "script.json").write_text(json.dumps(j))
    assert cli("run", d, "--until", "script")[0] == 0
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"]["script"] == 0 and "redo" not in meta
    # 重做套用完之後，再換掉驗證沒過的稿子照常算一次重寫
    assert cli("run", d, "--from", "validate", "--until", "validate", "--force")[0] == 1
    j["turns"][0]["text"] += " Right."
    (d / "responses" / "script.json").write_text(json.dumps(j))
    assert cli("run", d, "--until", "script")[0] == 0
    assert json.loads((d / "meta.json").read_text())["retries"]["script"] == 1


def test_force_redo_from_plan_resets_plan_and_script(tmp_path, fake):
    """#297：--from plan --force 會依序重做 plan、script，兩步的重寫次數都歸零。"""
    d = tmp_path / "s1-auto-0298"
    assert cli("draw", "--seed", "7", "--out", d)[0] == 0
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(plan_response(d)))
    bad_script = FIX / "set-sample" / "script.json"
    fake.queue(plan, bad_script, bad_script, bad_script)
    assert cli("run", d, "--text", "claude", "--until", "validate")[0] == 1
    meta = json.loads((d / "meta.json").read_text())
    meta["retries"] = {"plan": 2, "script": 2}
    meta["review_rewrites"] = {"plan": 1, "script": 1}
    (d / "meta.json").write_text(json.dumps(meta))
    fake.queue(plan, bad_script)
    assert cli("run", d, "--text", "claude", "--from", "plan", "--until", "script", "--force")[0] == 0
    meta = json.loads((d / "meta.json").read_text())
    assert meta["retries"] == {"plan": 0, "script": 0} and not meta.get("review_rewrites") and "redo" not in meta


# ---- #375：已錄音的題組被擋下時停下，不自動補答案、改稿、重抽 ----

@pytest.mark.parametrize("choice", [False, True])
def test_recorded_set_stops_without_fixing(gate, monkeypatch, choice):
    d, seen = gate
    seen["choice"] = choice
    monkeypatch.setattr(orchestrator, "_recorded", lambda d, content: True)
    monkeypatch.setattr(orchestrator, "fix_answers", lambda *a, **k: pytest.fail("已錄音不該補答案"))
    lines = []
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lines.append) == 1
    text = "\n".join(lines)
    assert "題組已錄音" in text and "two answers fit" in text and f"accept {d} ai_review" in text and "--from script --force" in text
    assert seen["prompts"] == [] and seen["plan_prompts"] == [] and seen["stages"] == [] and seen["located"] == []
    assert not (d / "events.jsonl").exists()                     # 不是到上限，不記 review_redo


def test_recorded_set_with_clean_review_goes_on(gate, monkeypatch):
    d, seen = gate
    seen["gate"] = []
    monkeypatch.setattr(orchestrator, "_recorded", lambda d, content: True)
    assert orchestrator._review_gate(d, {}, {"text": "claude"}, lambda m: None) == 0


def test_recorded_means_audio_that_still_matches_the_script(tmp_path):
    from src.content import load_content
    from src.core.meta import accept, load_meta, read_set, save_meta
    from tests.test_run import stamped_fixture
    content = load_content()
    d = stamped_fixture(tmp_path)
    assert orchestrator._recorded(d, content) is True               # 錄好、稿子沒動：重審被擋要停
    meta = load_meta(d)
    speak = meta["stages"].pop("speak")
    (d / "meta.json").write_text(json.dumps(meta))
    assert orchestrator._recorded(d, content) is True               # 舊題組有錄音、speak 沒登記：一樣算
    meta["stages"]["speak"] = speak
    script = json.loads((d / "script.json").read_text(encoding="utf-8"))
    script["turns"][0]["text"] += " Right."
    (d / "script.json").write_text(json.dumps(script))
    accept(meta, read_set(d), "script", "人重寫了稿子")
    save_meta(d, meta, read_set(d), None, content)
    assert orchestrator._recorded(d, content) is False              # 錄音已經過期：照舊自動處理
    shutil.rmtree(d / "audio")
    assert orchestrator._recorded(d, content) is False              # 沒有錄音檔
