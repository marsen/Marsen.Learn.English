"""set.json 的契約：schema/set.schema.json 是給網站那端的規格，打包出來的東西必須符合它。"""
import json

import jsonschema
import pytest

from src.steps.bundle import prepare_bundle

from .test_run import ROOT, stamped_fixture

SCHEMA = json.loads((ROOT / "schema" / "set.schema.json").read_text(encoding="utf-8"))
V = jsonschema.Draft202012Validator(SCHEMA)


def bundle_of(tmp_path):
    from src.content import load_content
    d = stamped_fixture(tmp_path)
    prep = prepare_bundle(d, load_content())
    assert prep["ok"], prep["problems"]
    return prep["set_json"]


def test_schema_itself_is_valid():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_real_bundle_matches_the_schema(tmp_path):
    assert list(V.iter_errors(bundle_of(tmp_path))) == []


def test_schema_version_matches_the_code():
    from src.steps.bundle import BUNDLE_SCHEMA_MINOR, BUNDLE_SCHEMA_VERSION
    assert SCHEMA["properties"]["schema_version"]["const"] == BUNDLE_SCHEMA_VERSION
    assert SCHEMA["properties"]["schema_minor"]["const"] == BUNDLE_SCHEMA_MINOR


@pytest.mark.parametrize("mutate,why", [
    (lambda s: s.pop("audio"), "缺 audio"),
    (lambda s: s["audio"].update(sha256="xyz"), "雜湊格式不對"),
    (lambda s: s["answers"]["answers"][0].update(answer_policy="fuzzy"), "未知的比對規則"),
    (lambda s: s["timing"]["events"][0].update(type="music"), "未知的事件類型"),
    (lambda s: s["timing"]["events"][0].update(text="洩漏逐字稿"), "時間軸不該帶逐字稿"),
    (lambda s: s["provenance"].pop("warnings"), "缺示警清單欄位"),
    (lambda s: s.update(schema_version=1), "版本不符"),
    (lambda s: s.pop("transcript"), "缺逐字稿"),
    (lambda s: s["transcript"]["turns"][0].pop("text"), "逐字稿的句子缺文字"),
    (lambda s: s["transcript"]["evidence"][0].update(turn="x"), "出處的句子編號格式不對"),
    (lambda s: s["provenance"]["ai_review"].pop("findings") if s["provenance"]["ai_review"] else s.update(schema_version=1), "缺 AI 發現欄位"),
])
def test_schema_rejects_broken_bundles(tmp_path, mutate, why):
    s = bundle_of(tmp_path)
    mutate(s)
    assert list(V.iter_errors(s)), why


def test_bundle_carries_transcript_matching_the_timing(tmp_path):
    s = bundle_of(tmp_path)
    assert s["schema_version"] == 2 and s["schema_minor"] == 2 and s["ielts_section"] == 1
    timing_ids = [e["id"] for e in s["timing"]["events"] if e["type"] == "turn"]
    assert [t["id"] for t in s["transcript"]["turns"]] == timing_ids
    assert {e["question_id"] for e in s["transcript"]["evidence"]} == {a["question_id"] for a in s["answers"]["answers"]}
    # 時間軸照舊不帶文字
    assert all("text" not in e and "speaker" not in e for e in s["timing"]["events"])


def test_transcript_problems_block_the_bundle():
    from src.steps.bundle import build_transcript
    script = {"turns": [{"id": "t1", "speaker": "A", "text": "a"}, {"id": "t2", "speaker": "B", "text": "b"}],
              "evidence": [{"question_id": "q01", "turn": "t9", "quote": "?"}]}
    timing = {"events": [{"type": "turn", "id": "t1"}, {"type": "pause", "id": "p1"}, {"type": "turn", "id": "t2"}]}
    _, ok = build_transcript(script, timing, ["q01"])
    assert any("t9" in p for p in ok)
    _, missing = build_transcript({**script, "evidence": []}, timing, ["q01"])
    assert any("q01" in p for p in missing)
    _, order = build_transcript(script, {"events": [{"type": "turn", "id": "t2"}, {"type": "turn", "id": "t1"}]}, [])
    assert any("時間軸" in p for p in order)


def test_read_bundle_accepts_any_minor_of_major_2(tmp_path):
    import hashlib
    import json as _json

    from src.steps.bundle import read_bundle
    audio = b"x" * 20_000
    base = {"audio": {"file": "audio.mp3", "bytes": len(audio), "sha256": hashlib.sha256(audio).hexdigest()}}
    (tmp_path / "audio.mp3").write_bytes(audio)
    for version in ({"schema_version": 2}, {"schema_version": 2, "schema_minor": 7}):
        (tmp_path / "set.json").write_text(_json.dumps({**base, **version}), encoding="utf-8")
        assert read_bundle(tmp_path)["set_json"]["schema_version"] == 2
    (tmp_path / "set.json").write_text(_json.dumps({**base, "schema_version": 3}), encoding="utf-8")
    with pytest.raises(ValueError):
        read_bundle(tmp_path)
