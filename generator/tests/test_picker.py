"""notebook 最上面的控制區：抽新題、選題組、AI 回覆方式。選擇都存在檔案裡，不放在變數。"""
import json
import shutil

import pytest

pytest.importorskip("ipywidgets")

from src import nb, nb_state  # noqa: E402
from src.providers.text import claude_cli  # noqa: E402
from src.content import load_content  # noqa: E402
from src.steps.draw import draw  # noqa: E402


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    monkeypatch.setattr(claude_cli, "claude_command", lambda: "claude")   # 假裝有 claude，不看這台機器裝了什麼
    return tmp_path


@pytest.fixture
def shown(monkeypatch):
    items = []
    monkeypatch.setattr("IPython.display.display", lambda *a, **k: items.extend(a))
    return items


def test_new_set_names_are_sequential_per_topic(root):
    a = nb_state.new_set(topic="airport-customs", seed=1)
    b = nb_state.new_set(topic="airport-customs", seed=2)
    c = nb_state.new_set(topic="gym-membership", seed=3)
    assert (a, b, c) == ("s1-airport-0001", "s1-airport-0002", "s1-gym-0001")
    assert all((root / "results" / "sets" / n / "skeleton.json").exists() and (root / "results" / "sets" / n / "meta.json").exists() for n in (a, b, c))
    assert nb_state.current_set() == nb_state.set_ref("s1-gym-0001")           # 最後抽的就是目前題組


def test_random_draw_picks_a_topic_and_matches_plain_draw(root):
    c = load_content()
    for seed in (5, 17, 99):
        name = nb_state.new_set(seed=seed)
        sk = json.loads((root / "results" / "sets" / name / "skeleton.json").read_text())
        expected = draw(seed, c["topics"], c["recipes"], c["profile"])
        slots = [{k: v for k, v in s.items() if k not in ("value", "wrong_value")} for s in sk["slots"]]      # 抽好的值看同一層的題組（#406），在 test_values.py 測
        assert sk["topic"] == expected["topic"] and slots == expected["slots"]      # 和命令列不指定主題時抽出的一樣
        assert name.startswith("s1-" + sk["topic"].split("-")[0])


def test_unknown_topic_is_an_error(root):
    with pytest.raises(ValueError, match="沒有這個主題"):
        nb_state.new_set(topic="nope")


def test_current_set_is_remembered_and_forgotten_when_folder_gone(root):
    assert nb_state.current_set() is None
    name = nb_state.new_set(seed=1)
    assert nb_state.current_set() == nb_state.set_ref(name)
    shutil.rmtree(root / "results" / "sets" / name)
    assert nb_state.current_set() is None


def test_text_mode_persists_and_falls_back_without_claude(root, monkeypatch):
    assert nb_state.text_mode() == "claude"
    nb_state.save_state(text="manual")
    assert nb_state.text_mode() == "manual"
    nb_state.save_state(text="claude")
    monkeypatch.setattr(claude_cli, "claude_command", lambda: None)
    assert nb_state.text_mode() == "manual"                      # 沒有 claude 指令一律手動


def test_step_needs_a_current_set_and_uses_saved_mode(root, monkeypatch):
    with pytest.raises(nb.StopRun, match="還沒有選題組"):
        nb.step("plan")
    seen = []
    monkeypatch.setattr(nb, "run_step", lambda set_dir, name, **flags: seen.append((set_dir, name, flags)))
    name = nb_state.new_set(seed=1)
    nb.step("plan")
    nb_state.save_state(text="manual")
    nb.step("bundle", out="out")
    nb.step("script", text="claude")                              # 明確指定的優先
    assert seen == [(nb_state.set_ref(name), "plan", {"text": "claude"}), (nb_state.set_ref(name), "bundle", {"out": "out", "text": "manual"}),
                    (nb_state.set_ref(name), "script", {"text": "claude"})]


def test_show_result_and_status_use_current_set(root, shown, capsys):
    nb.status()
    assert "還沒有選題組" in capsys.readouterr().out
    with pytest.raises(nb.StopRun, match="還沒有選題組"):
        nb.show_result()
    nb_state.new_set(seed=1)
    nb.status()
    assert "skeleton" in capsys.readouterr().out
    nb.show_result()
    assert "還不能試做" in shown[-1].value                        # 有題組但還沒錄音：說明缺什麼


def test_picker_panel_new_button_creates_selects_and_remembers(root, shown):
    nb.picker()
    panel = shown[-1]
    row, topic, mode, info, out = panel.children
    dd, new_btn = row.children
    assert "還沒有題組" in dd.options[0][0] and "還沒有題組" in info.value
    topic.value = "library-card"
    new_btn.click()
    names = nb_state.list_sets()
    assert len(names) == 1 and names[0].startswith("s1-library-")
    assert dd.value == nb_state.set_ref(names[0]) and "已抽籤" in dd.options[0][0]          # 下拉選單選到新題組並顯示進度
    assert nb_state.current_set() == nb_state.set_ref(names[0]) and names[0] in info.value
    topic.value = None                                                              # 🎲 隨機
    new_btn.click()
    assert len(nb_state.list_sets()) == 2 and nb_state.current_set() != nb_state.set_ref(names[0])
    dd.value = nb_state.set_ref(names[0])                                                   # 切回舊題組 → 存起來
    assert nb_state.current_set() == nb_state.set_ref(names[0])
    mode.value = "manual"
    assert nb_state.text_mode() == "manual"
    # 重開 notebook（重建畫面）後仍記得
    nb.picker()
    assert shown[-1].children[0].children[0].value == nb_state.set_ref(names[0]) and shown[-1].children[2].value == "manual"


def test_picker_without_claude_only_offers_manual(root, shown, monkeypatch):
    monkeypatch.setattr(claude_cli, "claude_command", lambda: None)
    nb.picker()
    mode = shown[-1].children[2]
    assert [v for _, v in mode.options] == ["manual"] and mode.value == "manual"
