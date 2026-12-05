"""語音提供者「mixed」：呼叫 speech/mixed/make_audio.py，照每個聲音的模型分派給 Kokoro、Breeze、Higgs。
每段念完一定用 Whisper 檢查、不合格重念（asr 參數不影響）。只能在 Apple Silicon 的 Mac 上跑，環境準備見 speech/mixed/README.md。"""
import os
import subprocess
from pathlib import Path

from .script_runner import run_make_audio, run_script

MIXED_DIR = Path(__file__).resolve().parents[3] / "speech" / "mixed"


def create_mixed_provider(python=None, popen=subprocess.Popen, engine_dir=MIXED_DIR):
    python = python or os.environ.get("QG_MIXED_PYTHON") or str(Path(engine_dir) / ".venv" / "bin" / "python")

    def synthesize(set_dir, out_dir, pause_seconds=20, check_seconds=30, scenario=None, asr=True, section=None, first_question=None, extra=()):
        # 只有不是 Section 1 時才多帶 section 的參數；Section 1 的參數和以前完全一樣
        # extra：逐句換（#291）的 --retake／--pick；那時排法沿用 audio/takes.json 記下的，上面的秒數、播報不會用到
        extra = (*(("--section", str(section), "--first-question", str(first_question or 1)) if section and section != 1 else ()), *extra)
        try:
            return run_make_audio("混用模型", engine_dir, python, popen, set_dir, out_dir, pause_seconds, check_seconds, scenario, extra)
        except RuntimeError as e:
            if str(e).startswith("無法執行"):
                raise RuntimeError(f"{e}（照 speech/mixed/README.md 建好環境，或用 QG_MIXED_PYTHON 指定 Python）") from None
            raise

    def compose(manifest, out_dir):
        """合成完整考卷的錄音：manifest 是 exam.json（各段的題組資料夾、題號從幾號開始、看題秒數），見 speech/mixed/make_exam.py。"""
        out = Path(out_dir).resolve()
        return run_script("混用模型", engine_dir, python, popen, [python, "make_exam.py", str(Path(manifest).resolve()), str(out)], out)

    def transcribe(audio, timing, out_json):
        """聽錄音作答（#307）：錄音照時間軸一輪一輪用 Whisper 轉回文字，寫到 out_json（見 speech/mixed/listen_asr.py）。"""
        out = Path(out_json).resolve()
        try:
            run_script("Whisper 轉文字", engine_dir, python, popen,
                       [python, "listen_asr.py", str(Path(audio).resolve()), str(Path(timing).resolve()), str(out)], out.parent)
        except RuntimeError as e:
            if str(e).startswith("無法執行"):
                raise RuntimeError(f"{e}（照 speech/mixed/README.md 建好環境，或用 QG_MIXED_PYTHON 指定 Python）") from None
            raise
        return out

    return {"name": "mixed", "synthesize": synthesize, "compose": compose, "transcribe": transcribe}
