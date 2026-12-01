"""AI 設定 qgen.toml（#298）：claude 不讀任何設定檔，模型由出題工具自己的設定決定；缺了就報錯，不寫預設值。"""
import pytest

from src import settings
from src.settings import ConfigError, ai_model, ai_prompt_cache, load_ai_settings, step_settings


def test_repo_has_qgen_toml_with_model():
    assert settings.CONFIG_FILE.name == "qgen.toml" and settings.CONFIG_FILE.exists()
    assert isinstance(ai_model(), str) and ai_model()


def test_step_overrides_model_and_effort(tmp_path):
    """#308：[ai.steps.<步驟>] 覆寫 model、effort，沒寫的欄位用 [ai]。"""
    f = tmp_path / "qgen.toml"
    f.write_text('[ai]\nmodel = "opus"\neffort = "medium"\n\n[ai.steps.blind]\nmodel = "haiku"\n\n[ai.steps.script]\neffort = "low"\n', encoding="utf-8")
    assert step_settings("blind", f) == {"model": "haiku", "effort": "medium"}
    assert step_settings("script", f) == {"model": "opus", "effort": "low"}
    assert step_settings("plan", f) == {"model": "opus", "effort": "medium"}
    assert ai_model("blind", path=f) == "haiku" and ai_model(path=f) == "opus"


def test_effort_is_optional(tmp_path):
    """effort 沒寫是 None：不帶 --effort，用模型預設。"""
    f = tmp_path / "qgen.toml"
    f.write_text('[ai]\nmodel = "opus"\n\n[ai.steps.blind]\nmodel = "sonnet"\n', encoding="utf-8")
    assert step_settings("blind", f) == {"model": "sonnet", "effort": None} and step_settings("plan", f) == {"model": "opus", "effort": None}


@pytest.mark.parametrize("text, match", [
    ('[ai]\nmodel = "opus"\neffort = "bogus"\n', "effort"),
    ('[ai]\nmodel = "opus"\n[ai.steps.script]\neffort = "Low"\n', "effort"),
    ('[ai]\nmodel = "opus"\n[ai.steps.blnd]\nmodel = "haiku"\n', "不認得的步驟"),
    ('[ai]\nmodel = "opus"\n[ai.steps.blind]\nmodle = "haiku"\n', "只能寫"),
    ('[ai]\nmodel = "opus"\n[ai.steps.blind]\nmodel = ""\n', "model"),
    ('[ai]\nmodel = "opus"\n[ai.steps.blind]\nmodel = 3\n', "model"),
    ('[ai]\nmodel = "opus"\n[ai.steps]\nblind = "haiku"\n', "表格"),
])
def test_bad_step_settings_are_errors(tmp_path, text, match):
    """寫錯就報錯：claude 收到不認得的 effort 只警告、照預設跑，照樣花錢。"""
    f = tmp_path / "qgen.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=match):
        load_ai_settings(f)


def test_reads_file_only_once(tmp_path):
    f = tmp_path / "qgen.toml"
    f.write_text('[ai]\nmodel = "opus"\n', encoding="utf-8")
    assert ai_model(path=f) == "opus"
    f.write_text('[ai]\nmodel = "sonnet"\n', encoding="utf-8")
    assert ai_model(path=f) == "opus"                     # 啟動時讀一次，之後沿用


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="qgen.toml"):
        load_ai_settings(tmp_path / "qgen.toml")


@pytest.mark.parametrize("text", ["", "[ai]\n", '[ai]\nmodel = ""\n', "[ai]\nmodel = 3\n", '[other]\nmodel = "opus"\n'])
def test_missing_model_is_an_error(tmp_path, text):
    f = tmp_path / "qgen.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match="model"):
        load_ai_settings(f)


def test_broken_toml_is_an_error(tmp_path):
    f = tmp_path / "qgen.toml"
    f.write_text("[ai\nmodel = opus\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="格式錯誤"):
        load_ai_settings(f)


def test_prompt_cache_is_optional(tmp_path):
    """#311：不寫 prompt_cache 就是 None（不動 claude 的環境變數），寫了就讀出來。"""
    f = tmp_path / "qgen.toml"
    f.write_text('[ai]\nmodel = "opus"\n', encoding="utf-8")
    assert ai_prompt_cache(f) is None
    for value in ("5m", "1h", "off"):
        g = tmp_path / f"{value}.toml"
        g.write_text(f'[ai]\nmodel = "opus"\nprompt_cache = "{value}"\n', encoding="utf-8")
        assert ai_prompt_cache(g) == value


@pytest.mark.parametrize("value", ['"5min"', '"1H"', '""', "5", "true", '["5m"]'])
def test_bad_prompt_cache_is_an_error(tmp_path, value):
    """claude 收到不認得的值可能默默照預設跑，所以讀設定時就擋下來。"""
    f = tmp_path / "qgen.toml"
    f.write_text(f'[ai]\nmodel = "opus"\nprompt_cache = {value}\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="prompt_cache"):
        load_ai_settings(f)


def test_step_names_cover_every_ai_call():
    """[ai.steps.<步驟>] 認得的名字 = pipeline 的 AI 步驟＋另外呼叫 AI 的 answer_fix、choice_fix。新增 AI 步驟時要一起加，不然設定會被當成寫錯。"""
    from src.settings import AI_STEP_NAMES
    from src.steps import AI_STEPS
    assert set(AI_STEP_NAMES) == set(AI_STEPS) | {"answer_fix", "choice_fix", "listen"}
