"""語音提供者共用：在指定的資料夾用指定的 Python 跑 make_audio.py，進度一行一行即時轉出去。"""
import os
import subprocess
import sys
from pathlib import Path

from ...core.jsonio import jn


def run_make_audio(name, engine_dir, python, popen, set_dir, out_dir, pause_seconds, check_seconds, scenario, extra=()):
    out_dir = Path(out_dir).resolve()
    args = [python, "make_audio.py", str(Path(set_dir).resolve()), str(out_dir), "--pause", jn(pause_seconds), "--check", jn(check_seconds), *extra]
    if scenario:
        args += ["--scenario", scenario]
    return run_script(name, engine_dir, python, popen, args, out_dir)


def run_script(name, engine_dir, python, popen, args, out_dir):
    """跑一支錄音程式（args 是整行指令），成品是 out_dir 裡的 full.mp3 和 timing.json。"""
    try:
        proc = popen(args, cwd=str(engine_dir), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                     env={**os.environ, "PYTHONUNBUFFERED": "1"})
    except OSError as e:
        raise RuntimeError(f"無法執行 {python}：{e}")
    lines = []
    for line in proc.stdout:                       # 合成中的進度一行一行即時轉出去，畫面才看得到跑到哪
        line = line.rstrip("\n")
        lines.append(line)
        print(line, file=sys.stderr, flush=True)
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"{name} 合成失敗（結束碼 {code}）：{' / '.join([x for x in lines if x.strip()][-3:])}")
    return {"audio_path": out_dir / "full.mp3", "timing_path": out_dir / "timing.json", "log": "\n".join(lines)}
