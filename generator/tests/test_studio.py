"""工作室（#291，網站 /studio）讀的 JSON：只讀、草稿和打包的 set.json 同格式、還沒有的寫「還沒有」不報錯。"""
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


def test_list_shows_sets_and_exams(tmp_path, monkeypatch, capsys):
    root = _results(tmp_path, monkeypatch)
    stamped_fixture(root / "sets")
    (root / "exams" / "12345678").mkdir(parents=True)
    (root / "exams" / "12345678" / "exam.json").write_text(json.dumps({"sections": [{"set_dir": "/x/s1-fix-0001"}]}))
    assert main(["studio"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["format"] == 1
    assert [(i["kind"], i["id"]) for i in out["items"]] == [("set", "s1-fix-0001"), ("exam", "12345678")]
    assert out["items"][0]["bundle"] == "none" and out["items"][0]["slices"] is False
    assert out["items"][1]["sections"] == ["s1-fix-0001"]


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
