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
    monkeypatch.setattr(mk, "CACHE", tmp_path / "cache")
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


def test_cached_segments_are_not_synthesized_again(tmp_path, monkeypatch):
    run(tmp_path, monkeypatch, hear=None)
    said, log, *_ = run(tmp_path, monkeypatch, hear=None)
    assert [x for x in said if x[1] != "close"] == [] and all(x["cached"] for x in log)


def test_set_without_cast_stops():
    with pytest.raises(SystemExit):
        mk.voices_for(None)


def test_checks_log_is_json(tmp_path, monkeypatch):
    _, log, *_ = run(tmp_path, monkeypatch, hear=lambda a: "x")
    json.dumps(log, ensure_ascii=False)
