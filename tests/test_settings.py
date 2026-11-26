"""AI 設定 qgen.toml（#298）：claude 不讀任何設定檔，模型由出題工具自己的設定決定；缺了就報錯，不寫預設值。"""
import pytest

from src import settings
from src.settings import ConfigError, ai_model, ai_prompt_cache, load_ai_settings


def test_repo_has_qgen_toml_with_model():
    assert settings.CONFIG_FILE.name == "qgen.toml" and settings.CONFIG_FILE.exists()
    assert isinstance(ai_model(), str) and ai_model()


def test_reads_global_model_and_keeps_room_for_step_overrides(tmp_path):
    f = tmp_path / "qgen.toml"
    f.write_text('[ai]\nmodel = "sonnet"\n\n[ai.steps.blind]\nmodel = "haiku"\n', encoding="utf-8")
    s = load_ai_settings(f)
    assert s["model"] == "sonnet" and s["steps"] == {"blind": {"model": "haiku"}}
    assert ai_model("blind", path=f) == "sonnet"          # 每一步覆寫還沒實作（下一張 PBI），先一律用全域模型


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
