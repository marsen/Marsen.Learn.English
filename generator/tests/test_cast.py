"""選角：可重現、規則都成立，對話和驗證都跟著角色。"""
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core.cast import assign_cast, describe
from src.core.prompt_kit import speakers_text

VOICES = load_content()["voices"]
SPELLERS = {v["id"] for v in VOICES["voices"] if v["can_spell"]}


def skeleton(seed, variant="tourist", spells=True):
    slot = {"type": "name_spelled" if spells else "word", "trap": "none"}
    return {"seed": seed, "variant": variant, "slots": [slot]}


def casts(variant="tourist", spells=True, n=400):
    return [assign_cast(skeleton(s, variant, spells), VOICES) for s in range(n)]


def test_same_seed_gives_the_same_cast():
    assert assign_cast(skeleton(7), VOICES) == assign_cast(skeleton(7), VOICES)


def test_all_four_gender_pairs_appear():
    assert {(c["A"]["gender"], c["B"]["gender"]) for c in casts()} == {("m", "m"), ("m", "f"), ("f", "m"), ("f", "f")}


@pytest.mark.parametrize("spells", [True, False])
def test_one_voice_one_role_and_never_the_announcer(spells):
    for c in casts(spells=spells):
        assert c["A"]["id"] != c["B"]["id"]
        assert VOICES["announcer"] not in (c["A"]["id"], c["B"]["id"])


def test_same_gender_pairs_sound_different():
    for c in casts():
        a, b = c["A"], c["B"]
        assert a["gender"] != b["gender"] or a["age"] != b["age"] or a["accent"] != b["accent"]


def test_speller_only_uses_clear_letter_voices():
    for c in casts():
        assert c["speller"] == "B" and c["B"]["id"] in SPELLERS


def test_no_spelling_can_use_british_voices_for_the_customer():
    cs = casts(spells=False)
    assert all(c["speller"] is None for c in cs)
    assert any(c["B"]["accent"] == "en-GB" for c in cs)


def test_mixed_accents_appear():
    assert any(c["A"]["accent"] != c["B"]["accent"] for c in casts())


@pytest.mark.parametrize("variant, ages", [("student", {"young", "middle"}), ("retiree", {"old"}), ("parent", {"middle"}),
                                           ("family", {"middle"}), ("couple", {"middle", "old"})])
def test_customer_age_follows_the_situation(variant, ages):
    cs = casts(variant)
    assert {c["B"]["age"] for c in cs} <= ages
    assert {c["B"]["gender"] for c in cs} == {"m", "f"}


def test_clerk_can_be_old():
    assert any(c["A"]["age"] == "old" for c in casts())


def test_every_topic_variant_can_be_cast():
    for topic in load_content()["topics"]:
        for v in topic["variants"]:
            casts(v["id"], n=100)


def test_speakers_text_tells_the_writer_who_is_who():
    topic = {"speakers": [{"id": "A", "role": "clerk"}, {"id": "B", "role": "customer"}]}
    c = assign_cast(skeleton(1), VOICES)
    text = speakers_text(topic, c)
    assert describe(c["A"]) in text and describe(c["B"]) in text and "Only speaker B may spell" in text
    assert speakers_text(topic) == "  - A: clerk\n  - B: customer"


def test_v18_blocks_spelling_by_the_wrong_speaker():
    from src.steps.validate import SPELLED
    assert SPELLED.search("It's H-A-L-E.") and not SPELLED.search("a well-known place")


def test_kokoro_voices_never_spell():
    """Kokoro 念字母不清楚，只念對話。"""
    assert not [v["id"] for v in VOICES["voices"] if v["engine"] == "kokoro" and v["can_spell"]]
    for c in casts():
        assert c["B"]["engine"] != "kokoro"


def test_kokoro_voices_never_talk():
    """#373：店員、客人、一人獨白都不會抽到 Kokoro；旁白照舊用 Kokoro 的播報員。"""
    from src.core.cast import dialogue_pool
    for spells in (True, False):
        for c in casts(spells=spells):
            assert c["A"]["engine"] != "kokoro" and c["B"]["engine"] != "kokoro"
    for seed in range(200):
        assert assign_cast(skeleton(seed, spells=False), VOICES, speakers=["A"])["A"]["engine"] != "kokoro"
    assert all(v["engine"] != "kokoro" for v in dialogue_pool(VOICES))
    assert next(v for v in VOICES["voices"] if v["id"] == VOICES["announcer"])["engine"] == "kokoro"


def test_revoice_never_picks_kokoro():
    """#373：舊的 revoice（整套換聲音）也不會換成 Kokoro。"""
    from src.core.cast import revoice
    for seed in range(200):
        sk = dict(skeleton(seed, spells=seed % 2 == 0))
        sk["cast"] = assign_cast(sk, VOICES)
        v = revoice(sk, VOICES)
        assert v["A"]["engine"] != "kokoro" and v["B"]["engine"] != "kokoro"


def test_new_voices_have_reference_recordings():
    root = Path(__file__).resolve().parent.parent / "speech" / "voices"
    for v in VOICES["voices"]:
        if v["engine"] == "kokoro":
            assert "ref" not in v
        else:
            assert v["engine"] in ("breeze", "higgs") and (root / f"{v['ref']}.wav").exists() and (root / f"{v['ref']}.txt").exists(), v["id"]


def test_recast_replaces_an_existing_cast(tmp_path):
    from src.commands import cast as cast_step
    from src.errors import StepError
    sk = dict(skeleton(7), topic="car-rental", cast={"A": {"id": "old"}, "B": {"id": "old2"}, "speller": "B"})
    (tmp_path / "skeleton.json").write_text(json.dumps(sk))
    ctx = {"args": [str(tmp_path)], "flags": {}, "content": load_content()}
    with pytest.raises(StepError):
        cast_step.run(ctx)
    cast_step.run(dict(ctx, flags={"recast": True}))
    got = json.loads((tmp_path / "skeleton.json").read_text())
    # #284：重抽也照主題的國家選 Host 的口音，並寫下 locale
    assert got["cast"] == assign_cast(skeleton(7), VOICES, accent="en-GB") and got["cast"]["A"]["accent"] == "en-GB"
    assert got["locale"] == {"country": "GB", "host": "A"}


def test_revoice_keeps_every_role_and_only_changes_voices():
    """#271：換聲音時角色不變（口音、性別、年齡、誰拼字），寫好的對話才不用重寫。"""
    from src.core.cast import revoice
    for seed in range(300):
        sk = dict(skeleton(seed, spells=seed % 2 == 0))
        sk["cast"] = assign_cast(sk, VOICES)
        v = revoice(sk, VOICES)
        assert v == revoice(sk, VOICES) and v["speller"] == sk["cast"]["speller"] and v["A"]["id"] != v["B"]["id"]
        for r in ("A", "B"):
            assert describe(v[r]) == describe(sk["cast"][r])
        if v["speller"]:
            assert v[v["speller"]]["id"] in SPELLERS


def test_revoice_command_writes_voice_json_and_leaves_skeleton_alone(tmp_path):
    from tests.test_run import qgen
    sk = dict(skeleton(3), cast=None)
    sk["cast"] = assign_cast(sk, VOICES)
    (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
    before = (tmp_path / "skeleton.json").read_text(encoding="utf-8")
    code, out, _ = qgen("revoice", tmp_path)
    assert code == 0 and "speak" in out
    assert json.loads((tmp_path / "voice.json").read_text(encoding="utf-8"))["speller"] == "B"
    assert (tmp_path / "skeleton.json").read_text(encoding="utf-8") == before


def test_changing_voices_marks_the_recording_out_of_date(tmp_path):
    from src.core.meta import read_set, stamp
    (tmp_path / "voice.json").write_text('{"A": 1}', encoding="utf-8")
    meta = {"stages": {}, "retries": {"plan": 0, "script": 0}}
    stamp(meta, read_set(tmp_path), "speak")
    old = meta["stages"]["speak"]["from"]["voice"]
    (tmp_path / "voice.json").write_text('{"A": 2}', encoding="utf-8")
    assert old and read_set(tmp_path)["voice"] != json.loads('{"A": 1}')
    stamp(meta, read_set(tmp_path), "speak")
    assert meta["stages"]["speak"]["from"]["voice"] != old


@pytest.mark.parametrize("section, topic_id", [(2, "volunteer-programme"), (4, "roman-concrete")])
def test_recast_a_monologue_lists_only_its_speaker(tmp_path, section, topic_id):
    """#284：一人獨白（Section 2、4）只有 A，重抽不能因為找不到 B 當掉。"""
    from src.commands import cast as cast_step
    sec = load_content()["sections"][str(section)]
    topic = next(t for t in sec["topics"] if t["id"] == topic_id)
    snap = {"topic": topic, "recipes": sec["recipes"], "profile": sec["profile"]}
    (tmp_path / "content.json").write_text(json.dumps(snap), encoding="utf-8")
    sk = dict(skeleton(7, topic["variants"][0]["id"], spells=False), topic=topic_id, ielts_section=section,
              cast={"A": {"id": "old"}, "speller": None})
    (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
    out = cast_step.run({"args": [str(tmp_path)], "flags": {"recast": True}, "content": load_content()})["stdout"]
    got = json.loads((tmp_path / "skeleton.json").read_text(encoding="utf-8"))
    assert set(got["cast"]) == {"A", "speller"} and got["cast"]["A"]["id"] != "old"
    assert f"A：{got['cast']['A']['id']}" in out and "B：" not in out


def test_recast_leaves_the_skeleton_alone_when_it_fails(tmp_path, monkeypatch):
    """#284：選角或輸出出錯時，skeleton.json 不能留下半套寫入。"""
    from src.commands import cast as cast_step
    import src.core.cast as cast_mod
    sk = dict(skeleton(7), topic="car-rental", cast={"A": {"id": "old"}, "B": {"id": "old2"}, "speller": "B"})
    (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
    before = (tmp_path / "skeleton.json").read_text(encoding="utf-8")
    monkeypatch.setattr(cast_mod, "describe", lambda p: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        cast_step.run({"args": [str(tmp_path)], "flags": {"recast": True}, "content": load_content()})
    assert (tmp_path / "skeleton.json").read_text(encoding="utf-8") == before


def test_revoice_a_monologue_keeps_its_one_speaker():
    """#284：一人獨白只有 A，換聲音也只換 A。"""
    from src.core.cast import revoice
    sk = dict(skeleton(5, spells=False))
    sk["cast"] = assign_cast(sk, VOICES, speakers=["A"])
    v = revoice(sk, VOICES)
    assert set(v) == {"A", "speller"} and describe(v["A"]) == describe(sk["cast"]["A"])


def _old_snapshot(tmp_path, topic_id, section=None, rename=None):
    """#284 以前建的快照：主題沒有 country／host（情境也沒有）。"""
    content = load_content()
    pool = content["sections"][str(section)] if section else content
    topic = json.loads(json.dumps(next(t for t in pool["topics"] if t["id"] == topic_id)))
    topic.pop("country", None)
    topic.pop("host", None)
    for v in topic["variants"]:
        v.pop("country", None)
    if rename:
        topic["id"] = rename
    snap = {"topic": topic, "recipes": pool["recipes"], "profile": pool["profile"]}
    (tmp_path / "content.json").write_text(json.dumps(snap), encoding="utf-8")
    return topic


@pytest.mark.parametrize("section, topic_id", [(None, "tour-booking"), (4, "roman-concrete")])
def test_recast_an_old_snapshot_takes_the_country_from_the_current_topic(tmp_path, section, topic_id):
    """#284：快照沒有國家時，用目前題庫的同一個主題（英國），不能從隨機抽到的 Host 反推。"""
    from src.commands import cast as cast_step
    topic = _old_snapshot(tmp_path, topic_id, section)
    for seed in range(12):                                     # 換幾個種子：不限口音時總會抽到美國口音
        sk = dict(skeleton(seed, topic["variants"][0]["id"]), topic=topic_id, cast={"A": {"id": "old"}, "speller": None})
        (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
        cast_step.run({"args": [str(tmp_path)], "flags": {"recast": True}, "content": load_content()})
        got = json.loads((tmp_path / "skeleton.json").read_text(encoding="utf-8"))
        assert got["cast"]["A"]["accent"] == "en-GB" and got["locale"] == {"country": "GB", "host": "A"}


def test_recast_an_old_snapshot_of_a_removed_topic_keeps_the_original_country(tmp_path):
    """#284：題庫也沒有這個主題時，用題組原本選角的國家（locale_of：由原本的 Host 反推）。"""
    from src.commands import cast as cast_step
    topic = _old_snapshot(tmp_path, "car-rental", rename="gone-topic")
    for seed in range(12):
        old = assign_cast(skeleton(seed), VOICES, accent="en-US")
        sk = dict(skeleton(seed, topic["variants"][0]["id"]), topic="gone-topic", cast=old)
        (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
        cast_step.run({"args": [str(tmp_path)], "flags": {"recast": True}, "content": load_content()})
        got = json.loads((tmp_path / "skeleton.json").read_text(encoding="utf-8"))
        assert got["cast"]["A"]["accent"] == "en-US" and got["locale"]["country"] == "US"
