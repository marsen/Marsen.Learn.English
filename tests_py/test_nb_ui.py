"""notebook 互動畫面：不開瀏覽器，直接操作 ipywidgets 物件（填值、按按鈕），確認檔案與後續流程。"""
import json
import re

import pytest

pytest.importorskip("ipywidgets")

from qgen import nb, nb_ui  # noqa: E402
from tests_py.test_run import plan_response, stamped_fixture  # noqa: E402


@pytest.fixture
def shown(monkeypatch):
    """收集 display() 顯示的東西。"""
    items = []
    monkeypatch.setattr("IPython.display.display", lambda *a, **k: items.extend(a))
    return items


def find(panel, cls, **attrs):
    return [c for c in panel.children if isinstance(c, cls) and all(getattr(c, k, None) == v for k, v in attrs.items())]


def buttons(panel):
    import ipywidgets as w
    out = []
    for c in panel.children:
        out += [c] if isinstance(c, w.Button) else [x for x in getattr(c, "children", []) if isinstance(x, w.Button)]
    return {b.description: b for b in out}


def textareas(panel):
    import ipywidgets as w
    return [c for c in panel.children if isinstance(c, w.Textarea)]


def test_save_response_variants(tmp_path):
    f = tmp_path / "responses" / "plan.json"
    assert nb_ui.save_response(f, "   ")[0] is False
    ok, msg = nb_ui.save_response(f, "{不是 json")
    assert not ok and "合法的 JSON" in msg and not f.exists()
    assert nb_ui.save_response(f, "123")[0] is False
    assert nb_ui.save_response(f, '```json\n{"a": 1}\n```')[0] is True
    assert json.loads(f.read_text()) == {"a": 1}
    assert f.read_text().endswith("}\n")


def test_pending_ai_shows_panel_and_continues(tmp_path, shown):
    d = tmp_path / "s1-ui-0001"
    with pytest.raises(nb.StopRun):
        nb.run_step(d, until="plan", seed=7, ui=True)
    panel = shown[-1]
    assert "等 plan" in panel.children[0].value
    prompt_box, paste = textareas(panel)
    assert prompt_box.value == (d / "prompts" / "plan.md").read_text(encoding="utf-8")
    apply_btn = buttons(panel)["套用並繼續"]
    # 貼壞掉的 → 不存檔、顯示原因、不往下
    paste.value = "oops"
    apply_btn.click()
    assert not (d / "responses" / "plan.json").exists() and "合法的 JSON" in panel.children[-2].children[1].value
    # 貼好的（包在 ``` 裡）→ 存檔、套用；範圍到 plan 為止，所以不再停
    paste.value = "```json\n" + json.dumps(plan_response(d)) + "\n```"
    apply_btn.click()
    assert (d / "plan.json").exists() and apply_btn.disabled


def test_continue_hits_next_pending_with_new_panel(tmp_path, shown):
    d = tmp_path / "s1-ui-0002"
    with pytest.raises(nb.StopRun):
        nb.run_step(d, seed=7, ui=True)           # 全部：停在 plan
    panel = shown[-1]
    textareas(panel)[1].value = json.dumps(plan_response(d))
    buttons(panel)["套用並繼續"].click()
    assert (d / "plan.json").exists()
    assert "等 script" in shown[-1].children[0].value    # 接著停在 script，出現新的貼上畫面


def test_review_panel_requires_name_and_never_stamps_by_itself(tmp_path, shown):
    d = stamped_fixture(tmp_path)
    with pytest.raises(nb.StopRun):
        nb.run_step(d, "review", ui=True)
    panel = shown[-1]
    assert "等人工審稿" in panel.children[0].value and "<iframe" in panel.children[2].value
    assert "逐題核對" in panel.children[1].value and "逐字稿證據句" in panel.children[1].value     # 審稿時看得到每題的證據句
    ok = buttons(panel)["通過並繼續"]
    ok.click()                                       # 沒填姓名
    assert "請先輸入姓名" in panel.children[4].value
    assert "review" not in json.loads((d / "meta.json").read_text())["stages"]
    panel.children[3].children[0].value = "Marsen"
    ok.click()
    assert json.loads((d / "meta.json").read_text())["stages"]["review"]["by"] == "Marsen"


def test_review_skip_button_does_not_stamp(tmp_path, shown):
    d = stamped_fixture(tmp_path)
    with pytest.raises(nb.StopRun):
        nb.run_step(d, "review", ui=True)
    buttons(shown[-1])["略過審稿（成品標未審）"].click()
    assert "review" not in json.loads((d / "meta.json").read_text())["stages"]


def test_no_ui_when_not_requested(tmp_path, shown):
    with pytest.raises(nb.StopRun):
        nb.run_step(tmp_path / "s1-ui-0003", until="plan", seed=7, ui=False)
    assert shown == []


def banner_text(item):
    return item.value


def test_each_step_shows_banner_with_inputs_outputs_and_seconds(tmp_path, shown):
    d = tmp_path / "s1-ui-0004"
    nb.run_step(d, "draw", seed=7, ui=True)
    banner = shown[0]
    v = banner_text(banner)
    assert "▶ draw" in v and "［程式］" in v and "skeleton.json" in v and "執行前狀態：還沒做" in v
    assert "✓ 完成" in v and "秒" in v
    shown.clear()
    nb.run_step(d, "draw", ui=True)                      # 已抽過 → 略過
    assert "－ 略過" in banner_text(shown[0]) and "已是最新" in banner_text(shown[0])
    shown.clear()
    with pytest.raises(nb.StopRun):
        nb.run_step(d, "plan", ui=True)                  # manual 等回覆
    v = banner_text(shown[0])
    assert "▶ plan" in v and "［AI］" in v and "skeleton.json" in v and "plan.json" in v and "⏸ 等你處理" in v


def test_banner_shows_elapsed_seconds_while_running(tmp_path, shown, monkeypatch):
    import time
    seen = []
    real = nb._execute

    def slow(*a, **k):
        time.sleep(2.3)
        seen.append(shown[0].value)           # 還在執行時標頭的內容
        return real(*a, **k)

    monkeypatch.setattr(nb, "_execute", slow)
    nb.run_step(tmp_path / "s1-ui-0005", "draw", seed=7, ui=True)
    assert "執行中" in seen[0] and "已 2 秒" in seen[0]
    assert "✓ 完成" in shown[0].value


def test_interrupt_marks_banner_and_stops_timer(tmp_path, shown, monkeypatch):
    def boom(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(nb, "_execute", boom)
    with pytest.raises(KeyboardInterrupt):
        nb.run_step(tmp_path / "s1-ui-0006", "draw", seed=7, ui=True)
    assert "已中斷" in shown[0].value


def test_status_before_draw_is_friendly(tmp_path, capsys):
    nb.status(tmp_path / "nothing")
    assert "還沒有這套題" in capsys.readouterr().out


def test_relative_out_is_resolved_from_project_root_and_no_stray_result(tmp_path, monkeypatch, capsys):
    from qgen.content import ROOT
    seen = {}
    monkeypatch.setattr(nb, "_execute", lambda s, f, u, flags: (seen.update(flags) or (0, {})))
    monkeypatch.chdir(tmp_path)                           # 模擬 notebook 在別的資料夾執行
    assert nb.run_step("sets/x", "bundle", out="out", ui=False) is None
    assert seen["out"] == str(ROOT / "out")


def test_result_view_puts_paper_audio_answers_together(tmp_path, shown):
    import ipywidgets as w
    d = stamped_fixture(tmp_path)
    nb.show_result(d)
    view = shown[-1]
    head, audio, show, sheet, acc = view.children
    assert isinstance(audio, w.Audio) and audio.format == "mp3" and len(audio.value) > 1000
    plan = json.loads((d / "plan.json").read_text())
    first = plan["answers"][0]
    assert f"<b>{first['answer']}</b>" in sheet.value                       # 預設顯示答案
    assert "全長" in head.value
    show.value = False                                                      # 取消勾選 → 答案藏起來、答案表也收起來
    assert f"<b>{first['answer']}</b>" not in sheet.value and "Questions 1–" in sheet.value and acc.layout.display == "none"
    assert sheet.value.count("border-radius:50%") == len(plan["answers"])         # 每個空格一個編號圓圈
    show.value = True
    assert acc.layout.display == "" and f"<b>{first['answer']}</b>" in sheet.value
    table = acc.children[0].value
    assert "標準答案" in table and ("✓" in table or "✗" in table)            # 有盲答核對
    assert "逐字稿" in acc.get_title(1) and "<b>" in acc.children[1].value


def test_result_view_explains_what_is_missing(tmp_path, shown):
    nb.show_result(tmp_path)
    assert "還不能試做" in shown[-1].value and "audio/full.mp3" in shown[-1].value


def test_paper_looks_like_the_exam_sheet():
    paper = {"title": "Gym Form", "instruction": "Write NO MORE THAN TWO WORDS for each answer.", "section_styles": {"Notes": "list", "Story": "paragraph"},
             "rows": [{"label": "Fee", "parts": [{"text": "Waived"}]},
                      {"label": "Name", "section": "Notes", "parts": [{"blank": "q01"}]},
                      {"label": "Phone", "section": "Notes", "parts": [{"text": "call"}, {"blank": "q02"}, {"text": "."}]},
                      {"label": "x", "section": "Story", "inline": True, "parts": [{"text": "She arrived on"}, {"blank": "q03"}, {"text": "and left."}]}]}
    answers = [{"question_id": f"q0{i}", "answer": a} for i, a in enumerate(["Ann", "123", "Monday"], 1)]
    hidden, shown_ = nb_ui.paper_html(paper, answers, False), nb_ui.paper_html(paper, answers, True)
    assert "Questions 1–3" in hidden and "Gym Form" in hidden and "text-align:center" in hidden            # 標題置中、題號範圍
    assert "font-style:italic" in hidden and "<b>NO MORE THAN TWO WORDS</b>" in hidden                      # 說明斜體、全大寫片語加粗
    assert ">Notes<" in hidden and ">Story<" in hidden                                                       # 分段標題
    assert hidden.count("• ") == 2 and "Name: " in hidden and "Phone: " in hidden                            # list 段：項目符號與標籤
    assert "line-height:2.4" in hidden and "Story: " not in hidden and "x: " not in hidden                  # paragraph 段連成文字、inline 列不印標籤
    assert re.findall(r"vertical-align:middle'>(\d+)</span>", hidden) == ["1", "2", "3"]                    # 編號圓圈依序
    assert "<b>Ann</b>" not in hidden and all(f"<b>{a}</b>" in shown_ for a in ["Ann", "123", "Monday"])      # 答案顯示／隱藏
