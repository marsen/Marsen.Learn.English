"""步驟：speak（語音提供者）— 合成錄音與時間軸
讀：script.json、paper.json　寫：audio/full.mp3、audio/timing.json
實際合成交給語音提供者（providers/speech/）；這裡只負責轉交參數。
"""
from pathlib import Path

from ..providers.speech import DEFAULT_SPEECH, get_speech_provider
from .base import Step


def _run(ctx):
    flags = ctx["flags"]
    d = Path(ctx["args"][0] if ctx["args"] else ".").resolve()
    provider = get_speech_provider(flags.get("speech", DEFAULT_SPEECH))
    out = provider["synthesize"](
        set_dir=d, out_dir=d / "audio",
        pause_seconds=float(flags.get("pause", 20)), check_seconds=float(flags.get("check", 30)),
        scenario=flags.get("scenario"), asr=flags.get("asr") is True,
    )
    return {"dir": d, "stamps": [{"stage": "speak"}], "stdout": f"已寫入 {out['audio_path']}、{out['timing_path']}"}


STEP = Step(name="speak", kind="provider", needs=["script.json", "paper.json"], produces=["audio/full.mp3", "audio/timing.json"], chain="speak", run=_run)
