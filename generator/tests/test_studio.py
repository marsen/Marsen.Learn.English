"""工作室（#291，網站 /admin/sets/<編號>/edit）讀的 JSON：只讀、草稿和打包的 set.json 同格式、還沒有的寫「還沒有」不報錯。"""
import json

from src.cli import main
from src.studio import pace_settings

from .test_run import stamped_fixture
from .test_takes_cli import BOOK


def _results(tmp_path, monkeypatch):
    root = tmp_path / "results"
    (root / "sets").mkdir(parents=True)
    monkeypatch.setenv("QG_RESULTS", str(root))
    return root


def _snapshot(d):
    return {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}


def test_needs_an_id(tmp_path, monkeypatch, capsys):
    _results(tmp_path, monkeypatch)
    assert main(["studio"]) == 2


def test_view_is_a_draft_in_bundle_format_and_writes_nothing(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    d = stamped_fixture(root / "sets")
    (d / "audio" / "takes.json").write_text(json.dumps({**BOOK, "set_id": d.name}, ensure_ascii=False))
    before = _snapshot(root)
    assert main(["studio", d.name]) == 0
    assert _snapshot(root) == before                                   # 只讀：連事件紀錄都不寫
    v = json.loads(capsys.readouterr().out)
    assert v["kind"] == "set" and v["id"] == d.name
    assert v["draft"]["schema_version"] == 2 and v["draft"]["set_id"] == d.name and v["draft"]["transcript"]["turns"]
    assert v["bundle"]["state"] == "none"
    assert v["bundle"]["problems"] == []                               # 打包會被擋的原因（這套都最新，沒有）
    assert [s["id"] for s in v["slices"]] == ["intro-1", "t1-1"]
    assert v["slices"][1]["takes"][0]["audio"] is False                # 檔案不在：網站不給播
    assert v["listen"] is None and v["speech_check"] is None
    assert v["pace"] == pace_settings()


def test_view_says_what_is_missing_instead_of_failing(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    d = stamped_fixture(root / "sets")
    (d / "audio" / "full.mp3").unlink()
    assert main(["studio", d.name]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["draft"] is None and v["draft_missing"] == {"code": "missing", "files": ["audio/full.mp3"]}
    assert v["slices"] is None


def test_view_only_takes_an_id_inside_results(tmp_path, monkeypatch, capsys):
    _results(tmp_path, monkeypatch)
    assert main(["studio", "../etc"]) == 2
    assert main(["studio", "s1-none-0001"]) == 2 and "找不到" in capsys.readouterr().err


def test_exam_draft_is_the_composed_product(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    (root / "exams" / "12345678").mkdir(parents=True)
    (root / "exams" / "12345678" / "exam.json").write_text("{}")
    assert main(["studio", "12345678"]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["kind"] == "exam" and v["draft"] is None and v["bundle"]["state"] == "none"
    (root / "out" / "exams" / "12345678").mkdir(parents=True)
    (root / "out" / "exams" / "12345678" / "set.json").write_text(json.dumps({"schema_version": 3}))
    assert main(["studio", "12345678"]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["draft"] == {"schema_version": 3} and v["bundle"]["state"] == "fresh"


def test_pace_settings_come_from_qgen_toml(tmp_path):
    f = tmp_path / "qgen.toml"
    f.write_text("[studio]\npace_min_words = 4\npace_tolerance = 0.25\n")
    assert pace_settings(f) == {"min_words": 4, "tolerance": 0.25}
    f.write_text("[ai]\nmodel = 'x'\n")
    try:
        pace_settings(f)
        raise AssertionError("沒設定要報錯")
    except Exception as e:
        assert "pace_min_words" in str(e)


def test_exam_slices_are_the_sections_slices_on_the_exam_timeline(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    sd = root / "sets" / "s2-fix-0001"
    (sd / "audio").mkdir(parents=True)
    (sd / "audio" / "takes.json").write_text(json.dumps({**BOOK, "set_id": sd.name}, ensure_ascii=False))
    (sd / "audio" / "timing.json").write_text(json.dumps({"events": [{"id": "intro", "start": 0.0, "end": 1.0}, {"id": "t1", "start": 3.0, "end": 4.0}]}))
    ex = root / "exams" / "12345678"
    (ex / "audio").mkdir(parents=True)
    # exam.json 記的是別台電腦的絕對路徑：只認 results/sets 底下同名的
    (ex / "exam.json").write_text(json.dumps({"sections": [{"section": 2, "set_dir": "/elsewhere/s2-fix-0001"}]}))
    (ex / "audio" / "timing.json").write_text(json.dumps({"events": [{"id": "s2-intro", "start": 400.0, "end": 401.0}, {"id": "s2-t1", "start": 405.0, "end": 406.0}]}))
    assert main(["studio", "12345678"]) == 0
    v = json.loads(capsys.readouterr().out)
    got = [(s["id"], s["turn"], s["section"], s["start"], s["end"]) for s in v["slices"]]
    assert got == [("s2-intro-1", None, 2, 400.0, 401.0), ("s2-t1-1", "s2-t1", 2, 405.0, 406.0)]


def test_exam_without_any_sliced_section_has_no_slices(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    ex = root / "exams" / "12345678"
    (ex / "audio").mkdir(parents=True)
    (ex / "exam.json").write_text(json.dumps({"sections": [{"section": 1, "set_dir": "/x/s1-old-0001"}]}))
    (ex / "audio" / "timing.json").write_text(json.dumps({"events": []}))
    assert main(["studio", "12345678"]) == 0
    assert json.loads(capsys.readouterr().out)["slices"] is None


def test_exam_bundle_is_stale_after_a_section_changes(tmp_path, monkeypatch, capsys):
    import os
    root = _results(tmp_path, monkeypatch)
    sd = root / "sets" / "s1-fix-0001"
    (sd / "audio").mkdir(parents=True)
    (sd / "audio" / "full.mp3").write_bytes(b"x")
    ex = root / "exams" / "12345678"
    ex.mkdir(parents=True)
    (ex / "exam.json").write_text(json.dumps({"sections": [{"section": 1, "set_dir": "/x/s1-fix-0001"}]}))
    product = root / "out" / "exams" / "12345678" / "set.json"
    product.parent.mkdir(parents=True)
    product.write_text("{}")
    os.utime(sd / "audio" / "full.mp3", (1, 1))
    assert main(["studio", "12345678"]) == 0
    assert json.loads(capsys.readouterr().out)["bundle"]["state"] == "fresh"
    os.utime(product, (1, 1))                                          # 題組的錄音比成品新：重錄、換版本後還沒重組
    os.utime(sd / "audio" / "full.mp3", (2, 2))
    assert main(["studio", "12345678"]) == 0
    assert json.loads(capsys.readouterr().out)["bundle"]["state"] == "stale"
