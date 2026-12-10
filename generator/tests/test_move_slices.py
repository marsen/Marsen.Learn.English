"""move-slices（#330）：錄音片段從共用池搬進題組資料夾、旁白搬進 announce_cache，驗證錄音不變，驗證全過才清舊池子。
用假的模型、假的 mp3（PCM 原樣寫出），不載入真的模型、不叫 ffmpeg。"""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")

from src import move_slices as ms  # noqa: E402
from src.errors import StepError  # noqa: E402

TURNS = [
    {"id": "t1", "speaker": "A", "text": "Can I have your name?"},
    {"id": "t2", "speaker": "B", "text": "It's Kim, K-I-M. Thanks."},
]
CAST = {"A": {"id": "af_bella", "engine": "kokoro", "accent": "en-US"},
        "B": {"id": "higgs-gb-m-old-1", "engine": "higgs", "ref": "gb-m-old-1", "accent": "en-GB"}, "speller": "B"}
ORDER = ["kokoro", "breeze", "higgs"]


@pytest.fixture
def world(tmp_path, monkeypatch):
    """results（QG_RESULTS）、speech/mixed（舊池子、announce_cache）都在暫存資料夾；假模型、假 mp3。"""
    mk, me = ms.speech()
    mixed = tmp_path / "mixed"
    monkeypatch.setattr(ms, "MIXED_DIR", mixed)
    monkeypatch.setattr(mk, "LEGACY", mixed / "slice_cache")
    monkeypatch.setattr(mk, "ANNOUNCE", mixed / "announce_cache")
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))

    class Fake:
        def say(self, text, voice, seed=0):
            return np.linspace(-0.1, 0.1, int(mk.SR * 0.3 * len(text.split())) + seed, dtype=np.float32)

        def close(self):
            pass
    monkeypatch.setattr(mk, "ENGINE_CLASSES", {n: Fake for n in ORDER})

    def write(out_dir, set_id, audio, events):
        (Path(out_dir) / "full.mp3").write_bytes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        (Path(out_dir) / "timing.json").write_text(json.dumps({"set_id": set_id, "events": events}))
    monkeypatch.setattr(mk, "write", write)
    return SimpleNamespace(mk=mk, me=me, root=tmp_path / "results", legacy=mixed / "slice_cache", pool=mixed / "announce_cache")


def old_layout_set(w, name):
    """錄一套，再改回 #330 之前的樣子：片段的錄音在舊池子、takes.json 沒有 file。"""
    mk = w.mk
    d = w.root / "sets" / name
    d.mkdir(parents=True)
    (d / "script.json").write_text(json.dumps({"set_id": name, "turns": TURNS, "evidence": [{"question_id": "q1", "turn": "t2"}]}))
    (d / "skeleton.json").write_text(json.dumps({"cast": CAST}))
    (d / "paper.json").write_text(json.dumps({"rows": [{"parts": [{"text": "Name"}, {"blank": "q01"}]}]}))
    a = SimpleNamespace(pause=1.0, check=1.0, scenario="You will hear a call.", section=1, first_question=1)
    mk.compose(d, d / "audio", a, mk.Takes(d / "audio"), None, ORDER)
    book = json.loads((d / "audio" / "takes.json").read_text())
    w.legacy.mkdir(parents=True, exist_ok=True)
    for s in book["slices"]:
        for t in s["takes"]:
            src = (d / "audio" / t["file"]) if t["file"] else (w.pool / f"{t['key']}.npy")
            src.replace(w.legacy / f"{t['key']}.npy")
            t["file"] = None
    for f in w.pool.glob("*.json"):
        f.replace(w.legacy / f.name)
    (d / "audio" / "takes.json").write_text(json.dumps(book))
    os.utime(d / "audio" / "takes.json", (1_000_000_000, 1_000_000_000))
    return d


def exam(w, sets, closing="That is the end of the listening test."):
    e = w.root / "exams" / "12345678"
    (e / "audio").mkdir(parents=True)
    sections = [{"section": 1, "set_dir": f"/another/machine/{d.name}", "first_question": 1, "pause": 1.0, "check": 1.0,
                 "scenario": "You will hear a call."} for d in sets]
    (e / "exam.json").write_text(json.dumps({"set_id": "12345678", "sections": sections, "closing": closing}))
    np.save(w.legacy / f"{w.mk.Segment(w.mk.ANNOUNCER, 'say', closing).key}.npy", np.full(100, 0.05, np.float32))
    plans = w.me.load({"sections": [dict(s, set_dir=str(d)) for s, d in zip(sections, sets)]})
    audio = ms._exam_compose(w.me, w.mk, plans, lambda book: ms._old_fetch(w.mk, book), 2, closing)
    w.mk.write(e / "audio", "12345678", audio, [])
    (e / "audio" / "speech_check.json").write_text(json.dumps({"log": [{"key": w.mk.Segment(w.mk.ANNOUNCER, "say", closing).key, "voice": "bm_george", "kind": "say"}]}))
    return e


def run(**flags):
    return ms._run({"args": [], "flags": flags})["stdout"]


def snapshot(*roots):
    return {p: (p.read_bytes(), p.stat().st_mtime) for r in roots for p in sorted(Path(r).rglob("*")) if p.is_file()}


def test_dry_run_lists_and_changes_nothing(world):
    d = old_layout_set(world, "s1-a-0001")
    np.save(world.legacy / "ffffffffffffffff.npy", np.zeros(10, np.float32))          # 沒人用的
    (world.root / "sets" / "s1-old-0001").mkdir()
    before = snapshot(world.root, world.legacy.parent)
    out = run(**{"dry-run": True, "clean": True})
    assert snapshot(world.root, world.legacy.parent) == before
    assert "要搬進題組資料夾 4 片" in out and "旁白：要複製進 announce_cache 4 句" in out
    assert "沒人用的 1 片" in out and "s1-old-0001" in out and "--clean 會在驗證全過後刪掉" in out and "沒有改任何檔" in out
    assert d.exists()


def test_move_copies_into_the_set_folder_verifies_and_keeps_the_pool(world):
    """搬：對話、拼字進 audio/takes/<片段編號>/<n>.npy（位元組相同），旁白進 announce_cache；takes.json 修改時間不變；錄音驗證一致；舊池子不動。"""
    d = old_layout_set(world, "s1-a-0001")
    e = exam(world, [d])
    pool_before = snapshot(world.legacy)
    out = run()
    assert snapshot(world.legacy) == pool_before
    book = json.loads((d / "audio" / "takes.json").read_text())
    for s in book["slices"]:
        t = s["takes"][0]
        if s["kind"] == "announce":
            assert t["file"] is None and (world.pool / f"{t['key']}.npy").read_bytes() == (world.legacy / f"{t['key']}.npy").read_bytes()
        else:
            assert t["file"] == f"takes/{s['id']}/1.npy"
            assert (d / "audio" / t["file"]).read_bytes() == (world.legacy / f"{t['key']}.npy").read_bytes()
    assert (d / "audio" / "takes.json").stat().st_mtime == 1_000_000_000
    assert f"✓ {d.name}：兩種找法 PCM 相同，mp3 和現在的成品一模一樣" in out
    assert f"✓ 考卷 {e.name}：兩種找法 PCM 相同" in out and "可以加 --clean" in out
    assert "要搬進題組資料夾 0 片" in run()                                  # 再跑一次：沒有要搬的


def test_clean_removes_the_pool_only_after_verification_and_audio_still_composes(world):
    d = old_layout_set(world, "s1-a-0001")
    before = (d / "audio" / "full.mp3").read_bytes()
    out = run(clean=True)
    assert "已刪掉" in out and not world.legacy.exists()
    mk = world.mk
    a = SimpleNamespace(pause=1.0, check=1.0, scenario="You will hear a call.", section=1, first_question=1)
    mk.compose(d, d / "audio", a, mk.book_for(d / "audio", a), None, ORDER, allow_resynth=False)       # 搬完照樣組得起來、不用重念
    assert (d / "audio" / "full.mp3").read_bytes() == before
    assert "舊池子已清掉，只比成品，mp3 和現在的成品一模一樣" in run()


def test_clean_refuses_when_the_moved_audio_differs(world):
    """搬過去的檔被換掉（和舊池子組出來的不一樣）→ 列出 ✗、不刪舊池子。"""
    d = old_layout_set(world, "s1-a-0001")
    run()
    f = next((d / "audio" / "takes").glob("t2-1/1.npy"))
    np.save(f, np.zeros(5, np.float32))
    with pytest.raises(StepError, match="不刪舊池子") as e:
        run(clean=True)
    assert f"✗ {d.name}：新位置組出來的和舊池子組出來的不一樣" in str(e.value) and world.legacy.exists()


def test_interrupted_copy_leaves_no_half_file_and_rerun_finishes(world, monkeypatch):
    """複製到一半中斷：不留下只寫一半的檔、takes.json 不動，重跑就補完。"""
    d = old_layout_set(world, "s1-a-0001")
    book_before = (d / "audio" / "takes.json").read_bytes()
    real = ms.shutil.copyfile

    def crash(src, dst):
        Path(dst).write_bytes(Path(src).read_bytes()[:10])
        raise KeyboardInterrupt
    monkeypatch.setattr(ms.shutil, "copyfile", crash)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert not list((d / "audio").rglob("*.npy")) and (d / "audio" / "takes.json").read_bytes() == book_before
    monkeypatch.setattr(ms.shutil, "copyfile", real)
    assert "可以加 --clean" in run()


def test_stale_product_is_reported_but_not_blamed_on_the_move(world):
    """成品比片段舊（題組重錄後考卷沒重組）：兩種找法一樣就不算搬壞，標 △。"""
    d = old_layout_set(world, "s1-a-0001")
    (d / "audio" / "full.mp3").write_bytes(b"older product")
    out = run()
    assert f"△ {d.name}：兩種找法 PCM 相同；mp3 和現在的成品不同" in out and "可以加 --clean" in out


def test_unknown_flag_is_a_usage_error(world):
    with pytest.raises(StepError, match="用法"):
        run(force=True)
