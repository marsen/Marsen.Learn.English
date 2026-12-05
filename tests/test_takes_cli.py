"""逐句換（#291）的指令：slices 只讀列片段與版本；retake、pick 交給混用模型重組，組完重新登記錄音指紋（聽錄音作答、打包看得出過期）。"""
import json
from pathlib import Path

from src import takes as takes_mod
from src.cli import main
from src.core.meta import check_chain, load_meta, read_set

from .test_run import stamped_fixture

BOOK = {"version": 1, "set_id": "s1-fix-0001", "slicing": "sentence", "layout": {"pause": 20.0, "check": 30.0, "scenario": None, "section": 1, "first_question": 1},
        "slices": [
            {"id": "intro-1", "turn": None, "kind": "announce", "speaker": "announcer", "voice": "bm_george", "engine": "kokoro", "text": "Section 1.", "key": "k0",
             "start": 0.0, "end": 1.0, "selected": 1, "takes": [{"n": 1, "key": "k0", "file": None, "seed": 0, "ok": True, "why": "", "score": 0.0, "heard": "Section 1.", "seconds": 1.0}]},
            {"id": "t1-1", "turn": "t1", "kind": "say", "speaker": "B", "voice": "higgs-x", "engine": "higgs", "text": "Hello there.", "key": "k1",
             "start": 3.0, "end": 4.0, "selected": 2, "takes": [
                 {"n": 1, "key": "k1", "file": "takes/t1-1/1.wav", "seed": 0, "ok": False, "why": "語速 230 字／分", "score": 0.2, "heard": "Hello there", "seconds": 1.0},
                 {"n": 2, "key": "k1", "file": "takes/t1-1/2.wav", "seed": 3, "ok": True, "why": "", "score": 0.0, "heard": "Hello there.", "seconds": 1.1}]},
        ]}


def with_book(tmp_path):
    d = stamped_fixture(tmp_path)
    (d / "audio" / "takes.json").write_text(json.dumps(BOOK, ensure_ascii=False))
    return d


def test_slices_lists_every_slice_and_the_takes_of_one(tmp_path, capsys):
    d = with_book(tmp_path)
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    assert main(["slices", str(d)]) == 0
    out = capsys.readouterr().out
    assert "2 片" in out and "intro-1" in out and "旁白" in out and "t1-1" in out and "共 2 版，選第 2 版" in out and "3.00–4.00s" in out
    assert main(["slices", str(d), "t1-1"]) == 0
    out = capsys.readouterr().out
    assert "＊第 2 版  種子 3" in out and " 第 1 版  種子 0" in out and "檢查沒過（語速 230 字／分）" in out
    assert str(d / "audio" / "takes" / "t1-1" / "2.wav") in out
    assert {p: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before            # 只讀：連事件紀錄都不寫


def test_slices_says_what_is_wrong(tmp_path, capsys):
    d = stamped_fixture(tmp_path)
    assert main(["slices", str(d)]) == 1 and "舊題組" in capsys.readouterr().err
    d2 = with_book(tmp_path / "b")
    assert main(["slices", str(d2), "t9-1"]) == 2 and "沒有這一片" in capsys.readouterr().err
    assert main(["slices", str(d2), "t1-1", "--play", "7"]) == 2 and "沒有第 7 版" in capsys.readouterr().err


def test_retake_and_pick_recompose_then_register_the_new_recording(tmp_path, monkeypatch, capsys):
    d = with_book(tmp_path)
    calls = []

    def synthesize(set_dir, out_dir, extra=(), **kw):
        calls.append(list(extra))
        (out_dir / "full.mp3").write_bytes(b"new" * 100)                               # 重組出新的錄音
    monkeypatch.setattr(takes_mod, "get_speech_provider", lambda name: {"name": name, "synthesize": synthesize})
    old = load_meta(d)["stages"]["speak"]["audio"]
    assert main(["retake", str(d), "t1-1"]) == 0
    assert calls == [["--retake", "t1-1"]]
    meta = load_meta(d)
    assert meta["stages"]["speak"]["audio"] != old                                      # 登記新錄音：打包成品、聽錄音作答看得出是舊的
    assert next(o for o in check_chain(meta, read_set(d), None) if o["stage"] == "speak")["state"] == "ok"
    assert "t1-1 現在用第 2 版" in capsys.readouterr().out
    assert main(["pick", str(d), "t1-1", "1", "--allow-resynth"]) == 0
    assert calls[-1] == ["--pick", "t1-1", "1", "--allow-resynth"]
    events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert [(e["step"], e.get("slice"), e.get("take")) for e in events if e["step"] in ("retake", "pick")] == [("retake", "t1-1", 2), ("pick", "t1-1", 1)]


def test_retake_failure_is_reported_and_nothing_is_registered(tmp_path, monkeypatch, capsys):
    d = with_book(tmp_path)

    def synthesize(**kw):
        raise RuntimeError("混用模型 合成失敗（結束碼 2）：t9-1 沒有這一片")
    monkeypatch.setattr(takes_mod, "get_speech_provider", lambda name: {"name": name, "synthesize": synthesize})
    before = load_meta(d)["stages"]["speak"]
    assert main(["retake", str(d), "t9-1"]) == 1 and "沒有這一片" in capsys.readouterr().err
    assert load_meta(d)["stages"]["speak"] == before


def test_recording_with_kokoro_drops_the_slice_record(tmp_path, monkeypatch):
    """片段紀錄只有混用模型有；改用 --speech kokoro 錄，紀錄就對不上了，刪掉免得之後拿來重組。"""
    import importlib
    speak_mod = importlib.import_module("src.steps.speak")          # src.steps.speak 這個名字被步驟物件蓋掉了，拿模組本身
    d = with_book(tmp_path)
    monkeypatch.setattr(speak_mod, "get_speech_provider", lambda name: {"name": "kokoro", "synthesize": lambda **kw: {"audio_path": "a", "timing_path": "t"}})
    assert main(["speak", str(d), "--speech", "kokoro"]) == 0
    assert not (d / "audio" / "takes.json").exists()


def test_play_take_one_removes_the_temporary_wav(tmp_path, monkeypatch):
    """--play 第 1 版（快取的 npy）轉成暫存 wav 播，播完刪掉。"""
    import numpy as np
    d = with_book(tmp_path)
    cache = tmp_path / "mixed"
    (cache / "slice_cache").mkdir(parents=True)
    np.save(cache / "slice_cache" / "k0.npy", np.zeros(2400, dtype=np.float32))
    monkeypatch.setattr(takes_mod, "MIXED_DIR", cache)
    played = []
    monkeypatch.setattr(takes_mod.subprocess, "run", lambda cmd, check: played.append((Path(cmd[1]), Path(cmd[1]).exists())))
    assert main(["slices", str(d), "intro-1", "--play", "1"]) == 0
    assert played[0][1] is True and not played[0][0].exists()
