"""文字提供者「claude」：用 Claude Code 的非互動模式（claude -p）自動取得回覆，不需要 API key，走你的 Claude 訂閱。

- 每次呼叫都是全新的對話，而且在一個空的暫存資料夾裡執行（看不到專案裡的任何檔案），
  所以盲答不會看到答案，其他步驟也不會被專案設定影響。
- prompt 從標準輸入送進去；加 --output-format json，claude 回一個 JSON：AI 的回覆文字在 result，
  再從回覆文字取出 JSON（去掉 ``` 或前後說明）。同一個 JSON 裡的用量（token、估計費用、秒數、模型）回傳給呼叫的人記進 events.jsonl。
- 已經有 responses/<kind>.json（例如你手動放的）就直接用，不再呼叫；要重做先把它改名（run --force 會做）。
- 取不到合法 JSON（或 claude 回報 is_error）：原始輸出存成 responses/<kind>.failed.txt，丟 ProviderError，不會硬套用。
  ProviderError 的 event 帶著這次的用量（失敗也花了 token）。
- 只要 AI 回一段 JSON，所以關掉用不到的東西（LEAN_ARGS）：內建工具（--tools ""）、MCP 伺服器（--strict-mcp-config）、
  skill 和 slash 指令（--disable-slash-commands）、使用者／專案設定（--setting-sources ""）。每次呼叫的固定輸入從約 3 萬 token 降到約 3 千（#298）。
  --bare 更省但要 API key，訂閱方案不能用。
- 不讀設定檔，所以模型由出題工具自己的 qgen.toml 決定（src/settings.py）：建立提供者時讀一次，每次呼叫都帶 --model。
  指令列的 --model 優先於 qgen.toml。qgen.toml 沒有或沒寫 model 就報錯（ConfigError），不猜預設值。
指紋鏈記下的 mode 是 "claude"，model 是這次帶的 --model。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ...core.jsonio import dumps, read_json
from ...errors import ProviderError
from ...settings import ai_model

TIMEOUT_SECONDS = 900
LEAN_ARGS = ["--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", ""]
_VERSIONS = {}          # claude --version，一次執行查一次


def claude_version(exe):
    if exe not in _VERSIONS:
        try:
            p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
            _VERSIONS[exe] = p.stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            _VERSIONS[exe] = None
    return _VERSIONS[exe]


def parse_usage(reply):
    """claude -p --output-format json 的回覆 → 用量。缺的欄位記 None。"""
    u = reply.get("usage") or {}
    models = reply.get("modelUsage") or {}
    names = sorted(models, key=lambda k: -((models[k] or {}).get("costUSD") or 0))      # 用了不只一個模型時，花最多的排前面
    api_ms = reply.get("duration_api_ms")
    return {"input": u.get("input_tokens"), "cache_write": u.get("cache_creation_input_tokens"), "cache_read": u.get("cache_read_input_tokens"),
            "output": u.get("output_tokens"), "cost_usd": reply.get("total_cost_usd"), "model": "+".join(names) or None,
            "api_seconds": round(api_ms / 1000, 1) if isinstance(api_ms, (int, float)) else None}


def claude_command():
    """要呼叫的 claude 指令；QG_CLAUDE_BIN 可覆蓋（測試或自訂安裝位置用）。找不到回傳 None。"""
    exe = os.environ.get("QG_CLAUDE_BIN") or shutil.which("claude")
    return exe if exe and (os.path.exists(exe) or shutil.which(exe)) else None


def available():
    return claude_command() is not None


def extract_json(text):
    """從回覆文字取出 JSON：整段、``` 裡面、或第一個 { 到最後一個 }。取不到回傳 None。"""
    t = text.strip()
    candidates = [t]
    m = re.search(r"```[a-zA-Z]*\s*\n(.*?)\n?```", t, re.S)
    if m:
        candidates.append(m.group(1).strip())
    if "{" in t and "}" in t:
        candidates.append(t[t.index("{"): t.rindex("}") + 1])
    for c in candidates:
        try:
            data = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(data, (dict, list)):
            return data
    return None


def create_claude_provider(model=None):
    model = str(model) if model and model is not True else ai_model()      # 指令列 --model 優先，否則 qgen.toml；啟動時就讀，設定缺了馬上報錯
    def generate(kind, prompt, dir):
        d = Path(dir)
        response_file = d / "responses" / f"{kind}.json"
        if response_file.exists():
            return {"status": "done", "data": read_json(response_file), "model": None, "event": {"usage": None, "reused": True}}   # 沿用舊回覆：沒呼叫 AI，沒花 token
        exe = claude_command()
        if not exe:
            raise ProviderError("找不到 claude 指令（要先安裝 Claude Code 並登入）。沒有的話請改用手動模式：不要傳 text=\"claude\"")
        feedback = d / "prompts" / f"{kind}.feedback.md"
        full = prompt + ("\n\n" + feedback.read_text(encoding="utf-8") if feedback.exists() else "")
        args = ["-p", "--output-format", "json", *LEAN_ARGS, "--model", model]
        print(f"    呼叫 claude -p（{kind}），等它回覆，通常 1～2 分鐘…", file=sys.stderr, flush=True)
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="qgen-claude-") as cwd:   # 空資料夾：什麼檔案都看不到
            try:
                p = subprocess.run([exe, *args], input=full, capture_output=True, text=True, cwd=cwd, timeout=TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                raise ProviderError(f"claude 超過 {TIMEOUT_SECONDS} 秒沒回應")
        try:
            reply = json.loads(p.stdout)
        except ValueError:
            reply = None
        reply = reply if isinstance(reply, dict) else None
        event = {"usage": parse_usage(reply) if reply else None, "claude_version": claude_version(exe), "claude_args": args}

        def fail(message):
            e = ProviderError(message)
            e.event = event
            return e

        text = reply.get("result") if reply and isinstance(reply.get("result"), str) else None
        if p.returncode != 0:
            raise fail(f"claude 執行失敗（結束碼 {p.returncode}）：{(p.stderr or text or p.stdout).strip()[:500]}")
        print(f"    claude 回覆了（{time.time() - t0:.0f} 秒），檢查格式…", file=sys.stderr, flush=True)
        data = extract_json(text) if text is not None and not reply.get("is_error") else None
        if data is None:
            failed = d / "responses" / f"{kind}.failed.txt"
            failed.parent.mkdir(parents=True, exist_ok=True)
            failed.write_text(text if text is not None else p.stdout, encoding="utf-8")
            if reply and reply.get("is_error"):
                raise fail(f"claude 回報錯誤（{reply.get('subtype') or 'is_error'}），原始輸出存在 {failed}")
            raise fail(f"claude 的回覆不是合法的 JSON，原始輸出存在 {failed}")
        response_file.parent.mkdir(parents=True, exist_ok=True)
        response_file.write_text(dumps(data) + "\n", encoding="utf-8")
        return {"status": "done", "data": data, "model": model, "event": event}

    return {"name": "claude", "generate": generate}
