"""文字提供者「claude」：用 Claude Code 的非互動模式（claude -p）自動取得回覆，不需要 API key，走你的 Claude 訂閱。

- 每次呼叫都是全新的對話，而且在一個空的暫存資料夾裡執行（看不到專案裡的任何檔案），
  所以盲答不會看到答案，其他步驟也不會被專案設定影響。
- prompt 從標準輸入送進去；回覆是文字，從裡面取出 JSON（去掉 ``` 或前後說明）。
- 已經有 responses/<kind>.json（例如你手動放的）就直接用，不再呼叫；要重做先把它改名（run --force 會做）。
- 取不到合法 JSON：原始輸出存成 responses/<kind>.failed.txt，丟 ProviderError，不會硬套用。
指紋鏈記下的 mode 是 "claude"，model 是 "claude-cli（預設模型）"；用 --model 指定時記指定的名稱。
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

TIMEOUT_SECONDS = 900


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
    def generate(kind, prompt, dir):
        d = Path(dir)
        response_file = d / "responses" / f"{kind}.json"
        if response_file.exists():
            return {"status": "done", "data": read_json(response_file), "model": None}
        exe = claude_command()
        if not exe:
            raise ProviderError("找不到 claude 指令（要先安裝 Claude Code 並登入）。沒有的話請改用手動模式：不要傳 text=\"claude\"")
        feedback = d / "prompts" / f"{kind}.feedback.md"
        full = prompt + ("\n\n" + feedback.read_text(encoding="utf-8") if feedback.exists() else "")
        cmd = [exe, "-p"] + (["--model", str(model)] if model and model is not True else [])
        print(f"    呼叫 claude -p（{kind}），等它回覆，通常 1～2 分鐘…", file=sys.stderr, flush=True)
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="qgen-claude-") as cwd:   # 空資料夾：什麼檔案都看不到
            try:
                p = subprocess.run(cmd, input=full, capture_output=True, text=True, cwd=cwd, timeout=TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                raise ProviderError(f"claude 超過 {TIMEOUT_SECONDS} 秒沒回應")
        if p.returncode != 0:
            raise ProviderError(f"claude 執行失敗（結束碼 {p.returncode}）：{(p.stderr or p.stdout).strip()[:500]}")
        print(f"    claude 回覆了（{time.time() - t0:.0f} 秒），檢查格式…", file=sys.stderr, flush=True)
        data = extract_json(p.stdout)
        if data is None:
            failed = d / "responses" / f"{kind}.failed.txt"
            failed.parent.mkdir(parents=True, exist_ok=True)
            failed.write_text(p.stdout, encoding="utf-8")
            raise ProviderError(f"claude 的回覆不是合法的 JSON，原始輸出存在 {failed}")
        response_file.parent.mkdir(parents=True, exist_ok=True)
        response_file.write_text(dumps(data) + "\n", encoding="utf-8")
        return {"status": "done", "data": data, "model": (str(model) if model and model is not True else "claude-cli（預設模型）")}

    return {"name": "claude", "generate": generate}
