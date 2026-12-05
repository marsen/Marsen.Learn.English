"""步驟：speak（語音提供者）— 合成錄音與時間軸
讀：script.json、paper.json　寫：audio/full.mp3、audio/timing.json
實際合成交給語音提供者（providers/speech/）；這裡只負責轉交參數。
"""
from pathlib import Path

from ..core.jsonio import read_json
from ..errors import StepError
from ..providers.speech import DEFAULT_SPEECH, get_speech_provider
from .base import Step


S1_PAUSE_SECONDS, S1_CHECK_SECONDS = 20, 30      # Section 1 錄音實際用的看題、檢查秒數；合成完整考卷時沿用


def section_options(d, content, flags):
    """Section 1 以外的題組錄音要多帶的參數；Section 1（和沒有骨架的舊題組）回傳 None，參數和以前完全一樣。
    看題秒數、檢查秒數、題號從幾號開始都取自那個 section 的考試設定。
    播報那句依「情境 → 主題 → 預設」讀：抽到的情境有自己的 announce 就用它，沒有才用主題檔的，再沒有用預設句。"""
    skeleton = read_json(d / "skeleton.json") if (d / "skeleton.json").exists() else {}
    section = skeleton.get("ielts_section", 1)
    if section == 1:
        return None
    profile = content["profile"]
    topic = next(t for t in content["topics"] if t["id"] == skeleton["topic"])
    variant = next((v for v in topic.get("variants", []) if v["id"] == skeleton.get("variant")), {})
    return {"section": section, "first_question": profile["first_question"]["value"],
            "pause_seconds": float(flags.get("pause", profile["preview_seconds"]["value"])),
            "check_seconds": float(flags.get("check", profile["check_seconds"]["value"])),
            "scenario": flags.get("scenario") or variant.get("announce") or topic.get("announce") or f"You will hear a lecture about {topic['about']}."}


def _run(ctx):
    flags = ctx["flags"]
    d = Path(ctx["args"][0] if ctx["args"] else ".").resolve()
    provider = get_speech_provider(flags.get("speech", DEFAULT_SPEECH))
    other = section_options(d, ctx["content"], flags) if ctx.get("content") else None
    if other and provider["name"] != "mixed":
        raise StepError(f"Section {other['section']} 的錄音只支援混用模型（--speech mixed），不支援 {provider['name']}", 2)
    if provider["name"] != "mixed":
        (d / "audio" / "takes.json").unlink(missing_ok=True)      # 片段紀錄（#291）只有混用模型有；改用別的做法錄，舊紀錄就對不上了
    if other:
        out = provider["synthesize"](set_dir=d, out_dir=d / "audio", asr=flags.get("asr") is True, **other)
        return {"dir": d, "stamps": [{"stage": "speak"}], "stdout": f"已寫入 {out['audio_path']}、{out['timing_path']}"}
    out = provider["synthesize"](
        set_dir=d, out_dir=d / "audio",
        pause_seconds=float(flags.get("pause", S1_PAUSE_SECONDS)), check_seconds=float(flags.get("check", S1_CHECK_SECONDS)),
        scenario=flags.get("scenario"), asr=flags.get("asr") is True,
    )
    return {"dir": d, "stamps": [{"stage": "speak"}], "stdout": f"已寫入 {out['audio_path']}、{out['timing_path']}"}


STEP = Step(name="speak", kind="provider", needs=["script.json", "paper.json"], produces=["audio/full.mp3", "audio/timing.json"], chain="speak", run=_run)
