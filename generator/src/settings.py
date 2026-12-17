"""出題工具自己的 AI 設定：repo 根目錄的 qgen.toml（進版控）。

claude -p 呼叫時不讀任何 Claude Code 設定檔（--setting-sources ""），所以用哪個模型由這裡決定，不靠 ~/.claude/settings.json。
程式第一次要用時讀一次（之後沿用），沒有檔案或沒寫 model 就報錯，不寫預設值。

  [ai]
  model = "opus"            # 必填：全域模型
  prompt_cache = "5m"       # 選填：提示快取時效 "5m"／"1h"／"off"；不寫就照 Claude Code 自己決定（訂閱方案是 1 小時）（#311）
  effort = "medium"         # 選填：全域思考深度 low／medium／high／xhigh／max；不寫就不帶 --effort（用模型預設）（#308）
  [ai.steps.<步驟>]          # 選填：每一步覆寫 model、effort，沒寫的欄位用 [ai] 的（#308）
  model = "sonnet"
  effort = "low"
步驟名稱見 AI_STEP_NAMES。步驟名、欄位、effort 的值寫錯都報錯：claude 收到不認得的 effort 只會警告、照預設跑，照樣花錢。
"""
import tomllib
from pathlib import Path

from .paths import ROOT

CONFIG_FILE = ROOT / "qgen.toml"
_LOADED = {}


PROMPT_CACHE_VALUES = ("5m", "1h", "off")
EFFORT_VALUES = ("low", "medium", "high", "xhigh", "max")
AI_STEP_NAMES = ("plan", "script", "blind", "ai_review", "review_filter", "answer_fix", "choice_fix", "listen")     # listen：聽錄音作答（#307），不在出題流程裡
STEP_KEYS = ("model", "effort")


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
    effort = _effort(ai.get("effort"), path, "[ai]")
    _LOADED[key] = {"model": model.strip(), "prompt_cache": cache, "effort": effort, "steps": _steps(ai.get("steps"), path)}
    return _LOADED[key]


def _effort(value, path, where):
    if value is not None and value not in EFFORT_VALUES:
        raise ConfigError(f"{path} {where} 的 effort 只能是 {'、'.join(EFFORT_VALUES)}（或不寫），收到 {value!r}")
    return value


def _steps(steps, path):
    """[ai.steps.<步驟>] → {步驟: {"model": str | None, "effort": str | None}}。一次檢查完，有錯就報錯。"""
    if steps is None:
        return {}
    if not isinstance(steps, dict):
        raise ConfigError(f"{path} 的 [ai.steps] 要寫成 [ai.steps.<步驟>] 表格")
    out = {}
    for name, s in steps.items():
        where = f"[ai.steps.{name}]"
        if name not in AI_STEP_NAMES:
            raise ConfigError(f"{path} 有不認得的步驟 {where}：只能是 {'、'.join(AI_STEP_NAMES)}")
        if not isinstance(s, dict):
            raise ConfigError(f"{path} {where} 要是表格（底下寫 model、effort）")
        extra = [k for k in s if k not in STEP_KEYS]
        if extra:
            raise ConfigError(f"{path} {where} 只能寫 {'、'.join(STEP_KEYS)}，收到 {'、'.join(extra)}")
        model = s.get("model")
        if model is not None and (not isinstance(model, str) or not model.strip()):
            raise ConfigError(f"{path} {where} 的 model 要是非空字串，收到 {model!r}")
        out[name] = {"model": model.strip() if model else None, "effort": _effort(s.get("effort"), path, where)}
    return out


def step_settings(step=None, path=None):
    """這一步要用的 {"model": str, "effort": str | None}：[ai.steps.<步驟>] 有寫用它的，沒寫用 [ai] 全域。effort 是 None 就不帶 --effort。"""
    s = load_ai_settings(path)
    own = s["steps"].get(step) or {}
    return {"model": own.get("model") or s["model"], "effort": own.get("effort") or s["effort"]}


def ai_model(step=None, path=None):
    """這一步要用的模型（沒給 step 就是全域 model）。"""
    return step_settings(step, path)["model"]


def ai_prompt_cache(path=None):
    """提示快取時效："5m"、"1h"、"off"，沒寫是 None（不動 claude 的環境變數，照 Claude Code 自己決定）。"""
    return load_ai_settings(path)["prompt_cache"]
