"""混用模型錄音：照每個聲音的模型分派、拼字整串念、同一個角色同一個聲音、檢查不過就重念。用假的模型，不載入真的。"""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "speech" / "common"))
_spec = importlib.util.spec_from_file_location("mixed_make_audio", ROOT / "speech" / "mixed" / "make_audio.py")
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)

SCRIPT = {"set_id": "t", "turns": [
    {"id": "t1", "speaker": "A", "text": "Can I have your name?"},
    {"id": "t2", "speaker": "B", "text": "It's Kim, K-I-M. I paid £480 for 16 people."},
], "evidence": [{"question_id": "q1", "turn": "t2"}]}
GROUPS = [{"first": 1, "last": 1, "section": "", "t0": 0, "t1": 1, "break_after": None}]
ARGS = SimpleNamespace(scenario="You will hear a call.", pause=1, check=1)
CAST = {"A": {"id": "af_bella", "engine": "kokoro", "accent": "en-US"},
        "B": {"id": "higgs-gb-m-old-1", "engine": "higgs", "ref": "gb-m-old-1", "accent": "en-GB"}, "speller": "B"}


def fakes(said, bad_first=()):
    """假的模型：每個字回傳 0.1 秒的聲音（語速固定 600 字／分以下才合理，所以秒數照字數算）。"""
    class Fake:
        def __init__(self):
            self.name = type(self).__name__.lower()

        def say(self, text, voice, seed=0):
            said.append((self.name, voice["id"], text, seed))
            return np.ones(int(mk.SR * 0.4 * len(text.split())), dtype=np.float32) * 0.1

        def close(self):
            said.append((self.name, "close", "", 0))
    return {n: type(n.capitalize(), (Fake,), {}) for n in ("kokoro", "breeze", "higgs")}


def run(tmp_path, monkeypatch, hear):
    monkeypatch.setattr(mk, "ANNOUNCE", tmp_path / "announce")
    monkeypatch.setattr(mk, "LEGACY", tmp_path / "legacy")
    said = []
    monkeypatch.setattr(mk, "ENGINE_CLASSES", fakes(said))
    voices = mk.voices_for(CAST)
    segs = {}
    mk.lay_out(SCRIPT, GROUPS, ARGS, voices, lambda s: segs.setdefault(s.key, s) and mk.silence(0.01))
    log = []
    got = mk.synthesize(list(segs.values()), hear, ["kokoro", "breeze", "higgs"], log)
    audio, events = mk.lay_out(SCRIPT, GROUPS, ARGS, voices, lambda s: got[s.key])
    return said, log, audio, events


def test_each_voice_goes_to_its_own_model_and_one_model_at_a_time(tmp_path, monkeypatch):
    said, log, _, events = run(tmp_path, monkeypatch, hear=None)
    engines = [e for e, v, *_ in said if v != "close"]
    assert engines == sorted(engines, key=["kokoro", "breeze", "higgs"].index)      # 先全部 kokoro，再 higgs，不交錯
    assert ("kokoro", "close", "", 0) in said and ("higgs", "close", "", 0) in said
    assert {v for e, v, *_ in said if e == "higgs"} - {"close"} == {"higgs-gb-m-old-1"}        # B 講話和拼字都是同一個聲音
    assert {v for e, v, *_ in said if e == "kokoro"} - {"close"} == {"bm_george", "af_bella"}  # 播報和 A
    assert [e["id"] for e in events if e["type"] == "turn"] == ["t1", "t2"]


def test_spelling_is_one_string_and_numbers_become_words_for_new_models(tmp_path, monkeypatch):
    said, *_ = run(tmp_path, monkeypatch, hear=None)
    higgs = [t for e, v, t, _ in said if e == "higgs"]
    assert "K, I, M." in higgs
    assert any("four hundred and eighty pounds for sixteen people" in t for t in higgs)
    kokoro = [t for e, v, t, _ in said if v == "af_bella"]
    assert kokoro == ["Can I have your name?"]


def test_failed_check_retries_new_models_but_not_kokoro(tmp_path, monkeypatch):
    said, log, *_ = run(tmp_path, monkeypatch, hear=lambda a: "nothing")
    higgs_seeds = [s for e, v, t, s in said if e == "higgs" and t == "K, I, M."]
    assert higgs_seeds == [0, 1, 2]
    assert all(s == 0 for e, v, t, s in said if e == "kokoro")
    assert all(not x["ok"] for x in log)


def test_only_announcements_are_shared_across_sets(tmp_path, monkeypatch):
    """#330：旁白存進共用的 announce_cache，下次不重念；對話、拼字不放共用池（屬於題組，由片段紀錄存進題組資料夾）。"""
    run(tmp_path, monkeypatch, hear=None)
    assert list((tmp_path / "announce").glob("*.npy")) and all(
        json.loads(p.read_text())["voice"] == "bm_george" for p in (tmp_path / "announce").glob("*.json"))
    said, log, *_ = run(tmp_path, monkeypatch, hear=None)
    assert {v for _, v, *_ in said if v != "close"} == {"af_bella", "higgs-gb-m-old-1"}        # 播報員沒再念
    assert all(bool(x.get("cached")) == (x.get("voice") == "bm_george") for x in log)


def test_old_shared_pool_is_still_read_until_moved(tmp_path, monkeypatch):
    """#330：搬移前，舊共用池 slice_cache 裡有的照樣命中，不重念（搬移、清掉之前行為不變）。"""
    run(tmp_path, monkeypatch, hear=None)
    voices = mk.voices_for(CAST)
    segs = {}
    mk.lay_out(SCRIPT, GROUPS, ARGS, voices, lambda s: segs.setdefault(s.key, s) and mk.silence(0.01))
    (tmp_path / "legacy").mkdir()
    for s in segs.values():
        mk.np.save(tmp_path / "legacy" / f"{s.key}.npy", np.zeros(10, np.float32))
    said, log, *_ = run(tmp_path, monkeypatch, hear=None)
    assert [x for x in said if x[1] != "close"] == [] and all(x["cached"] for x in log)


def test_set_without_cast_stops():
    with pytest.raises(SystemExit):
        mk.voices_for(None)


def test_checks_log_is_json(tmp_path, monkeypatch):
    _, log, *_ = run(tmp_path, monkeypatch, hear=lambda a: "x")
    json.dumps(log, ensure_ascii=False)


def test_changing_a_voice_setting_means_the_cached_take_is_not_reused(tmp_path, monkeypatch):
    """review 20261116-01：快取要認語速、模型參數、參考錄音，改了設定才會生效。"""
    monkeypatch.setattr(mk, "ANNOUNCE", tmp_path / "announce")
    monkeypatch.setattr(mk, "LEGACY", tmp_path / "legacy")
    said = []
    classes = fakes(said)
    classes["kokoro"].settings = classmethod(lambda cls, v: {"speed": v.get("speed", 0.95)})
    monkeypatch.setattr(mk, "ENGINE_CLASSES", classes)
    v = {"id": "af_bella", "engine": "kokoro", "accent": "en-US"}
    same = mk.Segment(v, "say", "Hello there.")
    assert same.key == mk.Segment(dict(v), "say", "Hello there.").key
    assert same.key != mk.Segment(dict(v, speed=0.8), "say", "Hello there.").key


def test_real_engines_describe_speed_parameters_and_reference_recording():
    spec = importlib.util.spec_from_file_location("mixed_engines", ROOT / "speech" / "mixed" / "engines.py")
    eng = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eng)
    k = eng.ENGINES["kokoro"]
    assert k.settings({"id": "af_bella", "accent": "en-US"})["speed"] == 0.95
    assert k.settings({"id": "af_bella", "accent": "en-US", "speed": 0.8})["speed"] == 0.8
    assert k.settings({"id": "bm_george", "accent": "en-GB", "role": "announcer"})["speed"] == 0.92
    b, h = eng.ENGINES["breeze"], eng.ENGINES["higgs"]
    one, two = {"ref": "gb-m-old-1"}, {"ref": "gb-m-old-2"}
    assert b.settings(one)["ref"] != b.settings(two)["ref"] and b.settings(one) != h.settings(one)
    assert b.settings(one)["cfg_scale"] == 4


def test_kokoro_pace_is_logged_but_not_counted(tmp_path, monkeypatch):
    """Kokoro 的語速固定、Marsen 確認可以：太快只記下來，不算沒過。新模型照樣算。"""
    classes = fakes([])
    for c in classes.values():          # 念得很快：每個字 0.1 秒，約 600 字／分
        c.say = lambda self, text, voice, seed=0: np.ones(int(mk.SR * 0.1 * len(text.split())), dtype=np.float32) * 0.1
    monkeypatch.setattr(mk, "ANNOUNCE", tmp_path / "announce")
    monkeypatch.setattr(mk, "LEGACY", tmp_path / "legacy")
    monkeypatch.setattr(mk, "ENGINE_CLASSES", classes)
    v = {"id": "af_bella", "engine": "kokoro", "accent": "en-US"}
    h = {"id": "higgs-gb-m-old-1", "engine": "higgs", "ref": "gb-m-old-1", "accent": "en-GB"}
    text = "Can I have your full name and phone number please?"
    log = []
    mk.synthesize([mk.Segment(v, "say", text), mk.Segment(h, "say", text)], lambda a: text, ["kokoro", "higgs"], log)
    kok, hig = (next(x for x in log if x["voice"] == i) for i in ("af_bella", "higgs-gb-m-old-1"))
    assert kok["ok"] and "不計" in kok["why"]
    assert not hig["ok"] and "不計" not in hig["why"]


def test_read_as_reaches_the_engine_but_the_check_keeps_the_transcript(tmp_path, monkeypatch):
    """#310：稿子寫明的念法送進引擎；Whisper 比對仍用逐字稿原文。沒寫念法的段落快取鍵不變。"""
    script = {"set_id": "t", "turns": [
        {"id": "t1", "speaker": "A", "text": "Can I have your name?"},
        {"id": "t2", "speaker": "B", "text": "It's 8417263. Seventeen, not seventy.", "read_as": {"8417263": "84-17-263"}},
    ], "evidence": [{"question_id": "q1", "turn": "t2"}]}
    voices = mk.voices_for(CAST)
    segs = []
    mk.lay_out(script, GROUPS, ARGS, voices, lambda s: segs.append(s) or mk.silence(0.01))
    t2 = [s for s in segs if s.voice["id"] == "higgs-gb-m-old-1"]
    assert [s.text for s in t2] == ["It's eighty-four, seventeen, two six three. Seventeen, not seventy."]
    assert [s.want for s in t2] == ["It's 8417263. Seventeen, not seventy."]
    plain = []
    mk.lay_out(SCRIPT, GROUPS, ARGS, voices, lambda s: plain.append(s) or mk.silence(0.01))
    assert mk.Segment(voices["A"], "say", "Can I have your name?").key == next(s.key for s in plain if s.want == "Can I have your name?")
