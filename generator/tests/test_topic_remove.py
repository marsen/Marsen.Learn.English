"""#323：topic-remove 刪主題，主題檔和分配表一起清。"""
import json
from pathlib import Path

import pytest

from src import topic_remove as tr
from src.cli import main

ALLOC = {
    "note": "n",
    "sets": [
        {"set": 1, "s1": "a", "s2": ["b", "v1"], "s3": ["c", "v1"], "s4": ["d", "v1"]},
        {"set": 2, "s1": "e", "s2": ["b", "v2"], "s3": ["c", "v2"], "s4": ["d", "v2"]},
    ],
    "apart": [["b", "d"], ["c", "d"], ["a", "c"]],
}


def test_S1的格子變成null且不改原物件():
    new, r = tr.remove_from_allocation(ALLOC, "a")
    assert new["sets"][0]["s1"] is None and ALLOC["sets"][0]["s1"] == "a"
    assert r["slots"] == [(1, "s1")] and r["apart"] == [["a", "c"]]


def test_S2到S4的整格變成null且apart移除():
    new, r = tr.remove_from_allocation(ALLOC, "d")
    assert [s["s4"] for s in new["sets"]] == [None, None]
    assert r["slots"] == [(1, "s4"), (2, "s4")]
    assert new["apart"] == [["a", "c"]] and len(r["apart"]) == 2


def test_分配表沒用到的主題不改任何格子():
    new, r = tr.remove_from_allocation(ALLOC, "zzz")
    assert new == ALLOC and r == {"slots": [], "apart": []}


def test_重複刪除不出錯():
    once, _ = tr.remove_from_allocation(ALLOC, "b")
    twice, r = tr.remove_from_allocation(once, "b")
    assert twice == once and r["slots"] == []


@pytest.fixture
def fake_content(tmp_path, monkeypatch):
    (tmp_path / "topics").mkdir()
    (tmp_path / "topics" / "b.json").write_text("{}", encoding="utf-8")
    (tmp_path / "allocation.json").write_text(tr.dump_allocation(ALLOC), encoding="utf-8")
    monkeypatch.setattr(tr, "content_dir", lambda: tmp_path)
    return tmp_path


def test_指令刪主題檔並清分配表(fake_content, capsys):
    assert main(["topic-remove", "b"]) == 0
    assert not (fake_content / "topics" / "b.json").exists()
    plan = json.loads((fake_content / "allocation.json").read_text(encoding="utf-8"))
    assert [s["s2"] for s in plan["sets"]] == [None, None] and plan["apart"] == [["c", "d"], ["a", "c"]]
    out = capsys.readouterr().out
    assert "第 1 套 S2" in out and "b / d" in out and "不受影響" in out


def test_dry_run只印不改(fake_content, capsys):
    before = (fake_content / "allocation.json").read_text(encoding="utf-8")
    assert main(["topic-remove", "b", "--dry-run"]) == 0
    assert (fake_content / "topics" / "b.json").exists()
    assert (fake_content / "allocation.json").read_text(encoding="utf-8") == before
    assert "dry-run" in capsys.readouterr().out


def test_id不存在就報錯且不改(fake_content, capsys):
    before = (fake_content / "allocation.json").read_text(encoding="utf-8")
    assert main(["topic-remove", "nope"]) != 0
    assert (fake_content / "allocation.json").read_text(encoding="utf-8") == before
    assert "nope" in capsys.readouterr().err


def test_輸出版面和現有分配表一致():
    p = Path(__file__).resolve().parent.parent / "content" / "allocation.json"
    text = p.read_text(encoding="utf-8")
    assert tr.dump_allocation(json.loads(text)) == text
