"""語音提供者：負責「逐字稿 → 錄音檔與時間軸」。要換成別的 TTS，照下面的介面新增一個檔案、登記在這裡即可。

  provider["name"]
  provider["synthesize"](set_dir, out_dir, pause_seconds, check_seconds, scenario, asr)
    讀 set_dir 裡的 script.json 與 paper.json，把 full.mp3 與 timing.json 寫進 out_dir
    → { "audio_path", "timing_path", "log" }

timing.json 的格式是提供者之間共同的契約：{ set_id, total_seconds, events: [...] }，時間（秒）必須取自實際合成的音檔，不能用文字長度估算。
事件三種，都有 type、id、start、end：
  announce  播報詞（text）
  pause     看題或檢查的停頓（seconds、questions：題號範圍、group：第幾組）
  turn      對話的一輪（speaker、text，對應 script.json 的 turns）
"""
from .kokoro import create_kokoro_provider
from .mixed import create_mixed_provider

SPEECH_PROVIDERS = {"mixed": create_mixed_provider, "kokoro": create_kokoro_provider}
DEFAULT_SPEECH = "mixed"


def get_speech_provider(name=DEFAULT_SPEECH, **options):
    make = SPEECH_PROVIDERS.get(name)
    if not make:
        raise ValueError(f"沒有這個語音提供者：{name}（可用：{'、'.join(SPEECH_PROVIDERS)}）")
    return make(**options)
