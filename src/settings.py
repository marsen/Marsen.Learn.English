"""出題工具自己的 AI 設定：repo 根目錄的 qgen.toml（進版控）。

claude -p 呼叫時不讀任何 Claude Code 設定檔（--setting-sources ""），所以用哪個模型由這裡決定，不靠 ~/.claude/settings.json。
程式第一次要用時讀一次（之後沿用），沒有檔案或沒寫 model 就報錯，不寫預設值。

  [ai]
  model = "opus"            # 必填：全域模型
  prompt_cache = "5m"       # 選填：提示快取時效 "5m"／"1h"／"off"；不寫就照 Claude Code 自己決定（訂閱方案是 1 小時）（#311）
  [ai.steps.<步驟>]          # 預留：每一步覆寫 model／effort（還沒實作）
"""
import tomllib
from pathlib import Path

from .paths import ROOT

CONFIG_FILE = ROOT / "qgen.toml"
_LOADED = {}


PROMPT_CACHE_VALUES = ("5m", "1h", "off")


class ConfigError(ValueError):
    """qgen.toml 不存在、格式錯，或少了必填的設定。"""


def load_ai_settings(path=None):
    """讀 qgen.toml 的 [ai] → {"model": str, "prompt_cache": str | None, "steps": dict}。同一個檔案只讀一次。"""
    path = Path(path) if path else CONFIG_FILE
    key = str(path.resolve())
    if key in _LOADED:
        return _LOADED[key]
    if not path.exists():
        raise ConfigError(f"找不到 AI 設定檔 {path}：請在 repo 根目錄建立 qgen.toml，寫上 [ai] model = \"opus\"（見 README〈AI 設定（qgen.toml）〉）")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} 格式錯誤：{e}")
    ai = data.get("ai")
    model = ai.get("model") if isinstance(ai, dict) else None
    if not isinstance(model, str) or not model.strip():
        raise ConfigError(f"{path} 沒有設定模型：請在 [ai] 底下填 model（例如 model = \"opus\"）")
    cache = ai.get("prompt_cache")
    if cache is not None and cache not in PROMPT_CACHE_VALUES:
        raise ConfigError(f"{path} 的 prompt_cache 只能是 {'、'.join(PROMPT_CACHE_VALUES)}（或不寫），收到 {cache!r}")
    steps = ai.get("steps") or {}
    _LOADED[key] = {"model": model.strip(), "prompt_cache": cache, "steps": steps if isinstance(steps, dict) else {}}
    return _LOADED[key]


def ai_model(step=None, path=None):
    """這一步要用的模型。目前只有全域 model；step 是預留給每一步覆寫的位置（下一張 PBI）。"""
    return load_ai_settings(path)["model"]


def ai_prompt_cache(path=None):
    """提示快取時效："5m"、"1h"、"off"，沒寫是 None（不動 claude 的環境變數，照 Claude Code 自己決定）。"""
    return load_ai_settings(path)["prompt_cache"]
