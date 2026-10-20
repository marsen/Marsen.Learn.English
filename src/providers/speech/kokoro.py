"""語音提供者「Kokoro」：呼叫 speech/kokoro/make_audio.py，把 script.json 做成 full.mp3 與 timing.json。
Python 與模型的準備見 speech/kokoro/README.md。"""
import os
import subprocess
import sys
from pathlib import Path

from ...core.jsonio import jn

KOKORO_DIR = Path(__file__).resolve().parents[3] / "speech" / "kokoro"


def create_kokoro_provider(python=None, popen=subprocess.Popen, engine_dir=KOKORO_DIR):
    python = python or os.environ.get("QG_PYTHON") or sys.executable

    def synthesize(set_dir, out_dir, pause_seconds=20, check_seconds=30, scenario=None, asr=False):
        out_dir = Path(out_dir).resolve()
        args = [python, "make_audio.py", str(Path(set_dir).resolve()), str(out_dir), "--pause", jn(pause_seconds), "--check", jn(check_seconds)]
        if not asr:
            args.append("--no-asr")
        if scenario:
            args += ["--scenario", scenario]
        try:
            proc = popen(args, cwd=str(engine_dir), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         env={**os.environ, "PYTHONUNBUFFERED": "1"})
        except OSError as e:
            raise RuntimeError(f"無法執行 {python}：{e}（可用環境變數 QG_PYTHON 指定 Python）")
        lines = []
        for line in proc.stdout:                       # 合成中的進度一行一行即時轉出去，畫面才看得到跑到哪
            line = line.rstrip("\n")
            lines.append(line)
            print(line, file=sys.stderr, flush=True)
        code = proc.wait()
        if code != 0:
            raise RuntimeError(f"Kokoro 合成失敗（結束碼 {code}）：{' / '.join([x for x in lines if x.strip()][-3:])}")
        return {"audio_path": out_dir / "full.mp3", "timing_path": out_dir / "timing.json", "log": "\n".join(lines)}

    return {"name": "kokoro", "synthesize": synthesize}
