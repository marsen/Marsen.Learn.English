"""語音提供者「Kokoro」：呼叫 speech/kokoro/make_audio.py，把 script.json 做成 full.mp3 與 timing.json。
Python 與模型的準備見 speech/kokoro/README.md。"""
import os
import subprocess
import sys
from pathlib import Path

from .script_runner import run_make_audio

KOKORO_DIR = Path(__file__).resolve().parents[3] / "speech" / "kokoro"


def create_kokoro_provider(python=None, popen=subprocess.Popen, engine_dir=KOKORO_DIR):
    python = python or os.environ.get("QG_PYTHON") or sys.executable

    def synthesize(set_dir, out_dir, pause_seconds=20, check_seconds=30, scenario=None, asr=False):
        try:
            return run_make_audio("Kokoro", engine_dir, python, popen, set_dir, out_dir, pause_seconds, check_seconds, scenario, () if asr else ("--no-asr",))
        except RuntimeError as e:
            if str(e).startswith("無法執行"):
                raise RuntimeError(f"{e}（可用環境變數 QG_PYTHON 指定 Python）") from None
            raise

    return {"name": "kokoro", "synthesize": synthesize}
