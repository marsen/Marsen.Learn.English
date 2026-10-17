"""語音提供者：負責「逐字稿 → 錄音檔與時間軸」。要換成別的 TTS，照下面的介面新增一個檔案、登記在這裡即可。

  provider["name"]
  provider["synthesize"](set_dir, out_dir, pause_seconds, check_seconds, scenario, asr)
    讀 set_dir 裡的 script.json 與 paper.json，把 full.mp3 與 timing.json 寫進 out_dir
    → { "audio_path", "timing_path", "log" }

timing.json 的格式是提供者之間共同的契約：{ set_id, total_seconds, events: [announce | pause | turn] }，見 docs/spec.md。
"""
from .kokoro import create_kokoro_provider

SPEECH_PROVIDERS = {"kokoro": create_kokoro_provider}


def get_speech_provider(name="kokoro", **options):
    make = SPEECH_PROVIDERS.get(name)
    if not make:
        raise ValueError(f"沒有這個語音提供者：{name}（可用：{'、'.join(SPEECH_PROVIDERS)}）")
    return make(**options)
