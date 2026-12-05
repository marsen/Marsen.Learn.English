"""文字提供者「claude」：用 Claude Code 的非互動模式（claude -p）自動取得回覆，不需要 API key，走你的 Claude 訂閱。

- 每次呼叫都是全新的對話，而且在一個空的暫存資料夾裡執行（看不到專案裡的任何檔案），
  每次都用同一個空資料夾 EMPTY_CWD（#311）：Claude Code 的系統提示裡有工作目錄的路徑，每次換一個隨機資料夾，
  路徑後面的系統提示（約 2,400 token）就永遠讀不到快取、每次重寫。資料夾不是空的、是 symlink、擁有者不是自己、群組／其他人可寫，就不用它，改用一次性的暫存資料夾（隔離優先）。
  所以盲答不會看到答案，其他步驟也不會被專案設定影響。
- prompt 從標準輸入送進去；加 --output-format json，claude 回一個 JSON：AI 的回覆文字在 result，
  再從回覆文字取出 JSON（去掉 ``` 或前後說明）。同一個 JSON 裡的用量（token、估計費用、秒數、模型）回傳給呼叫的人記進 events.jsonl。
- 已經有 responses/<kind>.json（例如你手動放的）就直接用，不再呼叫；要重做先把它改名（run --force 會做）。
- 取不到合法 JSON（或 claude 回報 is_error）：原始輸出存成 responses/<kind>.failed.txt，丟 ProviderError，不會硬套用。
  ProviderError 的 event 帶著這次的用量（失敗也花了 token）。
- 只要 AI 回一段 JSON，所以關掉用不到的東西（LEAN_ARGS）：內建工具（--tools ""）、MCP 伺服器（--strict-mcp-config）、
  skill 和 slash 指令（--disable-slash-commands）、使用者／專案設定（--setting-sources ""）。每次呼叫的固定輸入從約 3 萬 token 降到約 3 千（#298）。
  也不把對話存到 ~/.claude/projects/（--no-session-persistence，#311）：回覆已存在 responses/、用量在 events.jsonl，從不 resume。
  --bare 更省但要 API key，訂閱方案不能用。
- 系統提示也換掉（SYSTEM_ARGS，--system-prompt，#308）：Claude Code 原本的系統提示約 3,000 token，出題用不到，
  只留一小段「照 user 訊息做、只回一個 JSON」。Claude Code 自己還會加約 600 token，拿不掉。
- 不讀設定檔，所以模型由出題工具自己的 qgen.toml 決定（src/settings.py）：建立提供者時讀一次，每次呼叫都帶這一步的 --model，
  有設定 effort 就帶 --effort（[ai.steps.<步驟>] 沒寫的用 [ai]，#308）。指令列的 --model 優先於 qgen.toml，而且蓋過每一步的設定。qgen.toml 沒有或沒寫 model 就報錯（ConfigError），不猜預設值。
- 提示快取時效也由 qgen.toml 的 prompt_cache 決定（#311）。用環境變數帶（優先順序最高；--settings 的 promptCacheTtl 也行，但環境變數才關得掉快取）（2.1.332 實測）：
  "5m"／"1h" → CLAUDE_CODE_PROMPT_CACHE_TTL，"off" → DISABLE_PROMPT_CACHING=1。有設定時先拿掉繼承來的其他快取環境變數
  （例如 FORCE_PROMPT_CACHING_5M 優先順序比較高），只留這一個，才是 qgen.toml 說了算。沒設定就不動環境變數（訂閱方案 claude 自己用 1 小時）。
  帶了哪個記在事件的 claude_env；usage 另記 claude 回報的 5 分鐘／1 小時快取寫入各多少（cache_write_5m、cache_write_1h）。
指紋鏈記下的 mode 是 "claude"，model 是這次帶的 --model。
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
import time
from pathlib import Path

from ...core.jsonio import dumps, read_json
from ...errors import ProviderError
from ...settings import ai_prompt_cache, load_ai_settings, step_settings

TIMEOUT_SECONDS = 900
LEAN_ARGS = ["--tools", "", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--no-session-persistence"]
# 換掉 Claude Code 自己的系統提示（#308）：原本約 3,000 token 都是寫程式、用工具、環境的說明，出題用不到；
# 出題規則全在指示檔（user 訊息）裡。只留「照 user 訊息做、只回一個 JSON」。改這段文字要重新量（claude_args 會記下內容）。
SYSTEM_PROMPT = ("You are one step of a program that writes IELTS-style listening practice material. "
                 "The user message contains the whole task. Follow it exactly. "
                 "Reply with exactly one JSON object as the task specifies: no code fences, no commentary.")
SYSTEM_ARGS = ["--system-prompt", SYSTEM_PROMPT]
CACHE_ENV = {"5m": {"CLAUDE_CODE_PROMPT_CACHE_TTL": "5m"}, "1h": {"CLAUDE_CODE_PROMPT_CACHE_TTL": "1h"}, "off": {"DISABLE_PROMPT_CACHING": "1"}}
_CACHE_VARS = ("FORCE_PROMPT_CACHING_5M", "ENABLE_PROMPT_CACHING_1H", "CLAUDE_CODE_PROMPT_CACHE_TTL", "CLAUDE_CODE_MESSAGES_PROMPT_CACHE_TTL")
EMPTY_CWD = Path(tempfile.gettempdir()) / "qgen-claude-empty"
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
    cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
    return {"input": u.get("input_tokens"), "cache_write": u.get("cache_creation_input_tokens"), "cache_read": u.get("cache_read_input_tokens"),
            "cache_write_5m": cc.get("ephemeral_5m_input_tokens"), "cache_write_1h": cc.get("ephemeral_1h_input_tokens"),
            "output": u.get("output_tokens"), "cost_usd": reply.get("total_cost_usd"), "model": "+".join(names) or None,
            "api_seconds": round(api_ms / 1000, 1) if isinstance(api_ms, (int, float)) else None}


def claude_env(prompt_cache):
    """qgen.toml 的 prompt_cache → (給 claude 的完整環境變數或 None＝照原樣繼承, 這次特別帶的變數)。"""
    if prompt_cache is None:
        return None, {}
    extra = CACHE_ENV[prompt_cache]
    env = {k: v for k, v in os.environ.items() if k not in _CACHE_VARS and not k.startswith("DISABLE_PROMPT_CACHING")}
    return {**env, **extra}, dict(extra)


def _safe_empty_dir(path):
    st = os.lstat(path)                                   # lstat：symlink 本身，不跟過去
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        return False
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        return False
    if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False
    return not any(Path(path).iterdir())


@contextmanager
def empty_cwd():
    """claude 的工作目錄：固定的空資料夾 EMPTY_CWD（系統提示每次一樣，快取讀得到）。
    不夠安全就不用，改用一次性的暫存資料夾：不是空的、是 symlink、擁有者不是自己、群組或其他人可以寫（別人可能放檔案進去讓 AI 看到）。"""
    try:
        EMPTY_CWD.mkdir(mode=0o700, parents=True, exist_ok=True)
        usable = _safe_empty_dir(EMPTY_CWD)
    except OSError:
        usable = False
    if usable:
        yield str(EMPTY_CWD)
        return
    with tempfile.TemporaryDirectory(prefix="qgen-claude-") as cwd:
        yield cwd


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
    load_ai_settings()                      # 啟動時就讀 qgen.toml，設定缺了或寫錯馬上報錯
    cli_model = str(model) if model and model is not True else None       # 指令列 --model 優先，而且蓋過每一步的設定
    prompt_cache = ai_prompt_cache()        # 啟動時讀一次；環境變數在每次呼叫時才組（拿當時的環境）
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
        step = step_settings(kind)          # 這一步的 model／effort：[ai.steps.<kind>] 沒寫就用 [ai]（#308）
        model = cli_model or step["model"]
        args = ["-p", "--output-format", "json", *LEAN_ARGS, *SYSTEM_ARGS, "--model", model, *(["--effort", step["effort"]] if step["effort"] else [])]
        print(f"    呼叫 claude -p（{kind}），等它回覆，通常 1～2 分鐘…", file=sys.stderr, flush=True)
        env, extra_env = claude_env(prompt_cache)
        t0 = time.time()
        with empty_cwd() as cwd:   # 空資料夾：什麼檔案都看不到
            try:
                p = subprocess.run([exe, *args], input=full, capture_output=True, text=True, cwd=cwd, env=env, timeout=TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                raise ProviderError(f"claude 超過 {TIMEOUT_SECONDS} 秒沒回應")
        try:
            reply = json.loads(p.stdout)
        except ValueError:
            reply = None
        reply = reply if isinstance(reply, dict) else None
        event = {"usage": parse_usage(reply) if reply else None, "claude_version": claude_version(exe), "claude_args": args, "claude_env": extra_env}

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
