"""文字提供者：負責「給 prompt、拿回 JSON」。要換成呼叫 API 的實作，照下面的介面新增一個檔案、登記在這裡即可。

  provider["name"]                                   字串，會記進題組的 meta（mode）
  provider["generate"](kind, prompt, dir)            kind：plan | script | blind
    → { "status": "done", "data": ..., "model": ?, "event": ? }  data 是已解析的 JSON；event 是要記進 events.jsonl 的用量
                                                     （{"usage": {...}|None, "claude_version", "claude_args"}，沒有就是沒有記錄）
    → { "status": "pending", "instructions": ... }   還需要人做事（人工模式）
"""
from .claude_cli import create_claude_provider
from .manual import create_manual_provider

TEXT_PROVIDERS = {"manual": create_manual_provider, "claude": create_claude_provider}


def get_text_provider(name="manual", **options):
    make = TEXT_PROVIDERS.get(name)
    if not make:
        raise ValueError(f"沒有這個文字提供者：{name}（可用：{'、'.join(TEXT_PROVIDERS)}）")
    return make(**options)
