"""doctor：檢查這台機器能做到什麼。必要的缺了就標「缺」（結束碼 1）；選用的缺了只標「提醒」。"""
import importlib.util
import os
import shutil
import subprocess
import sys

from .providers.speech.kokoro import KOKORO_DIR
from .providers.speech.mixed import MIXED_DIR
from .settings import ConfigError, ai_model, ai_prompt_cache, load_ai_settings

OK, WARN, FAIL = "OK", "提醒", "缺"


def _module(name):
    return importlib.util.find_spec(name) is not None


def checks(content_loader, sets_dir, which=shutil.which, run=subprocess.run, env=os.environ):
    rows = []

    def add(level, label, msg):
        rows.append((level, label, msg))

    v = sys.version_info
    add(OK if v >= (3, 11) else FAIL, "Python", f"{v.major}.{v.minor}.{v.micro}" + ("" if v >= (3, 11) else "（需要 3.11 以上）"))
    try:
        c = content_loader()
        add(OK, "題庫", f"{len(c['topics'])} 個主題、{len(c['recipes'])} 組配方")
    except Exception as e:      # noqa: BLE001 — 任何讀不到都要如實回報，不能讓 doctor 自己崩潰
        add(FAIL, "題庫", f"讀不到 content/：{e}")
    try:
        sets_dir.mkdir(parents=True, exist_ok=True)
        probe = sets_dir / ".doctor-probe"
        probe.write_text("x")
        probe.unlink()
        add(OK, "results/sets", "可寫入")
    except OSError as e:
        add(FAIL, "results/sets", f"不能寫入：{e}")

    try:
        from .core.cast import describe, voice_coverage
        cov = voice_coverage(content_loader()["voices"])
        empty = [describe(c) for c in cov if not c["talk"] or not c["spell"]]
        thin = [describe(c) for c in cov if c not in empty and (c["talk"] < 2 or c["spell"] < 2)]
        unchecked = sum(c["unchecked"] for c in cov)
        msg = f"{len(cov)} 類都有聲音能念對話和拼字" if not empty else f"沒有可用聲音：{'、'.join(empty)}"
        if thin:
            msg += f"；只有 1 個：{'、'.join(thin)}"
        if unchecked:
            msg += f"；{unchecked} 個拼字還沒經人聽過"
        add(FAIL if empty else WARN if thin else OK, "聲音名單", msg)
    except Exception as e:      # noqa: BLE001 — 名單讀不到時題庫那一列已經報缺，這裡只說明
        add(FAIL, "聲音名單", f"讀不到：{e}")

    claude = env.get("QG_CLAUDE_BIN") or "claude"
    add(OK if which(claude) else WARN, "claude 指令", "找到了（可用 --text claude 自動模式）" if which(claude) else "找不到；只能用手動模式（貼 AI 回覆）。自動模式需要先安裝並登入 Claude Code")

    try:
        s = load_ai_settings()
        own = "、".join(f"{k} " + "／".join(v for v in (o["model"], o["effort"] and f"effort {o['effort']}") if v) for k, o in s["steps"].items())
        add(OK, "AI 設定（qgen.toml）", f"模型 {ai_model()}；effort {s['effort'] or '沒設定（模型預設）'}；提示快取 {ai_prompt_cache() or '沒設定（照 Claude Code 自己決定）'}"
            + (f"；每一步：{own}" if own else ""))
    except ConfigError as e:
        add(WARN, "AI 設定（qgen.toml）", f"{e}；自動模式（--text claude）會停下來")

    add(OK if _module("ipywidgets") and _module("jupyterlab") else WARN, "Notebook 介面", "已安裝" if _module("ipywidgets") and _module("jupyterlab") else "沒裝 jupyterlab／ipywidgets；用 uv sync 安裝，或只用指令列")

    ffmpeg = which("ffmpeg")
    add(OK if ffmpeg else WARN, "ffmpeg", ffmpeg or "找不到；錄音（speak）需要它")
    models = [KOKORO_DIR / "models" / n for n in ("kokoro-v1.0.onnx", "voices-v1.0.bin")]
    missing = [m.name for m in models if not m.exists()]
    add(OK if not missing else WARN, "Kokoro 模型", "齊全" if not missing else f"缺 {'、'.join(missing)}（見 speech/kokoro/README.md）")
    py = env.get("QG_PYTHON") or sys.executable
    try:
        r = run([py, "-c", "import kokoro_onnx, numpy"], capture_output=True, text=True, timeout=60)
        add(OK if r.returncode == 0 else WARN, "Kokoro 套件", f"{py} 可載入" if r.returncode == 0 else f"{py} 缺 kokoro-onnx／numpy（錄音用；可設 QG_PYTHON 指向裝好的 Python）")
    except (OSError, subprocess.TimeoutExpired) as e:
        add(WARN, "Kokoro 套件", f"無法檢查：{e}")
    mpy = env.get("QG_MIXED_PYTHON") or str(MIXED_DIR / ".venv" / "bin" / "python")
    try:
        r = run([mpy, "-c", "import mlx_audio, mlx_whisper, kokoro_onnx"], capture_output=True, text=True, timeout=120)
        add(OK if r.returncode == 0 else WARN, "混用模型環境", f"{mpy} 可載入" if r.returncode == 0 else f"{mpy} 缺套件（預設的錄音要用；見 speech/mixed/README.md）")
    except (OSError, subprocess.TimeoutExpired) as e:
        add(WARN, "混用模型環境", f"沒有建好（預設的錄音要用；見 speech/mixed/README.md）：{e}")
    return rows


def format_rows(rows):
    return "\n".join(f"  {lv.ljust(3)}  {label.ljust(12)} {msg}" for lv, label, msg in rows)
