"""#373 revoice --no-kokoro：用 Kokoro 的角色換成同口音、同性別、同年齡的 Breeze／higgs，只重錄那些角色的片段。
用假的模型、不載入 Whisper（同 test_takes.py），不會真的跑語音模型。"""
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core.cast import NO_DIALOGUE_ENGINES, assign_cast, describe, swap_out
from tests.test_takes import ORDER, TURNS, args, mk
from tests.test_takes import env as _fake_models  # noqa: F401 — fixture：假的模型

VOICES = load_content()["voices"]
BY_ID = {v["id"]: v for v in VOICES["voices"]}
KOKORO_TALKERS = [v for v in VOICES["voices"] if v["engine"] == "kokoro" and v["id"] != VOICES["announcer"]]


def category(v):
    return v["accent"], v["gender"], v["age"]


@pytest.mark.parametrize("kokoro", KOKORO_TALKERS, ids=lambda v: v["id"])
def test_kokoro_role_gets_a_breeze_or_higgs_voice_of_the_same_kind(kokoro):
    """每個 Kokoro 聲音都換得掉：同口音、同性別、同年齡，換成 Breeze／higgs；另一個角色一個字都不動。"""
    for seed in range(30):
        other = assign_cast({"seed": seed, "variant": "tourist", "slots": [{"type": "word", "trap": "none"}]}, VOICES)["B"]
        if category(other) == category(kokoro):
            continue
        cast = {"A": kokoro, "B": other, "speller": "B" if other["can_spell"] else None}
        new, swaps = swap_out(cast, VOICES, seed)
        assert set(swaps) == {"A"} and swaps["A"][0] is kokoro
        assert new["A"]["engine"] in ("breeze", "higgs") and category(new["A"]) == category(kokoro)
        assert new["B"] is other and new["speller"] == cast["speller"]
        assert new["A"]["id"] != other["id"] and new["A"].get("ref") != other.get("ref")
        assert swap_out(cast, VOICES, seed) == (new, swaps)                         # 同一個種子永遠一樣


def test_monologue_and_both_roles_kokoro():
    """一人獨白只有 A；兩個角色都是 Kokoro 就兩個都換，彼此不同。"""
    new, swaps = swap_out({"A": BY_ID["bm_lewis"], "speller": None}, VOICES, 1)
    assert set(new) == {"A", "speller"} and set(swaps) == {"A"} and describe(new["A"]) == describe(BY_ID["bm_lewis"])
    for seed in range(50):
        new, swaps = swap_out({"A": BY_ID["bf_alice"], "B": BY_ID["bm_daniel"], "speller": None}, VOICES, seed)
        assert set(swaps) == {"A", "B"} and new["A"]["id"] != new["B"]["id"]
        assert all(new[r]["engine"] not in NO_DIALOGUE_ENGINES for r in ("A", "B"))


def test_no_kokoro_means_nothing_changes():
    cast = {"A": BY_ID["higgs-gb-m-old-1"], "B": BY_ID["breeze-gb-f-middle-1"], "speller": None}
    new, swaps = swap_out(cast, VOICES, 3)
    assert swaps == {} and new == cast


def fake_voices():
    """一類只有幾個聲音的小名單：看得出硬規則、軟規則怎麼選。"""
    v = lambda i, engine="breeze", ref=None, spell=True, checked=True: {  # noqa: E731
        "id": i, "engine": engine, "accent": "en-GB", "gender": "m", "age": "middle", "can_spell": spell, "spell_checked": checked,
        **({"ref": ref} if ref else {})}
    return {"announcer": "boss", "voices": [v("boss", "kokoro"), v("old", "kokoro"), v("b1", ref="r1"), v("h1", "higgs", ref="r1"),
                                            v("b2", ref="r2", spell=False), v("b3", ref="r3", checked=False)]}


def test_never_the_same_voice_or_reference_recording_as_another_role():
    """硬規則：同一套其他角色用的聲音、同一段參考錄音（聽起來太像）都不選。"""
    voices = fake_voices()
    other = {"id": "b1", "engine": "breeze", "ref": "r1", "accent": "en-US", "gender": "f", "age": "young"}
    for seed in range(40):
        new, _ = swap_out({"A": {"id": "old", "engine": "kokoro", "accent": "en-GB", "gender": "m", "age": "middle"}, "B": other,
                           "speller": None}, voices, seed)
        assert new["A"]["id"] in ("b2", "b3")


def test_avoid_other_sections_when_possible_and_spellers_prefer_checked_voices():
    """軟規則：避開同一份考卷其他段的聲音（沒得選才不避）；拼字的角色只選能拼字的，優先選經人聽過的。"""
    voices = fake_voices()
    old = {"id": "old", "engine": "kokoro", "accent": "en-GB", "gender": "m", "age": "middle"}
    for seed in range(40):
        assert swap_out({"A": old, "speller": None}, voices, seed, avoid={"r1", "b3"})[0]["A"]["id"] == "b2"
        assert swap_out({"A": old, "speller": None}, voices, seed, avoid={"r1", "r2", "r3"})[0]["A"]["id"] in ("b1", "h1", "b2", "b3")
        assert swap_out({"A": old, "speller": "A"}, voices, seed)[0]["A"]["id"] in ("b1", "h1")
        assert swap_out({"A": old, "speller": "A"}, voices, seed, avoid={"r1"})[0]["A"]["id"] == "b3"


def test_no_candidate_says_who_cannot_be_replaced():
    voices = fake_voices()
    old = {"id": "old", "engine": "kokoro", "accent": "en-US", "gender": "f", "age": "old"}
    with pytest.raises(ValueError, match="沒有可換的"):
        swap_out({"A": old, "speller": None}, voices, 1)


# ---- 指令：dry-run、只重錄換掉的角色 ----


@pytest.fixture
def said(_fake_models):  # noqa: F811 — 參數是 fixture 的名字
    """假的模型念了什麼：[(模型, 聲音, 文字, 種子)]（test_takes.py 的 env）。"""
    return _fake_models

CAST = {"A": BY_ID["af_bella"], "B": BY_ID["higgs-gb-m-old-1"], "speller": "B"}


@pytest.fixture
def results(tmp_path, monkeypatch):
    root = tmp_path / "results"
    (root / "sets").mkdir(parents=True)
    monkeypatch.setenv("QG_RESULTS", str(root))
    return root


def make_set(results, name, cast=CAST):
    d = results / "sets" / name
    d.mkdir()
    turns = TURNS if "B" in cast else [dict(t, speaker="A") for t in TURNS]          # 一人獨白只有 A
    (d / "script.json").write_text(json.dumps({"set_id": name, "turns": turns, "evidence": [{"question_id": "q1", "turn": "t2"}]}))
    (d / "skeleton.json").write_text(json.dumps({"seed": 11, "cast": cast}))
    (d / "paper.json").write_text(json.dumps({"rows": [{"parts": [{"text": "Name"}, {"blank": "q01"}]}]}))
    return d


def make_exam(results, exam_id, sets):
    e = results / "exams" / exam_id
    e.mkdir(parents=True)
    (e / "exam.json").write_text(json.dumps({"set_id": exam_id, "sections": [{"section": i + 1, "set_dir": f"/elsewhere/{s.name}"} for i, s in enumerate(sets)]}))


def record(d):
    return mk.compose(d, d / "audio", args(), mk.Takes(d / "audio"), None, ORDER)


def snapshot(root):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(Path(root).rglob("*")) if p.is_file()}


def qgen(*argv):
    from src.cli import main
    return main(["revoice", *map(str, argv)])


@pytest.fixture
def speech(monkeypatch):
    """假的語音提供者：照指令收到的參數（--compose --allow-resynth）直接呼叫 make_audio 的 compose，用假的模型念。"""
    calls = []

    def synthesize(set_dir, out_dir, extra=(), **_):
        calls.append((Path(set_dir).name, tuple(extra)))
        assert tuple(extra) == ("--compose", "--allow-resynth")
        a = args()
        mk.compose(set_dir, out_dir, a, mk.book_for(out_dir, a), None, ORDER, True)
        return {}
    import src.no_kokoro as nk
    monkeypatch.setattr(nk, "get_speech_provider", lambda name: {"synthesize": synthesize})
    return calls


def test_dry_run_lists_the_mapping_and_changes_nothing(results, said, speech, capsys):
    a, b = make_set(results, "s1-a-0001"), make_set(results, "s4-b-0001", {"A": BY_ID["breeze-gb-m-middle-1"], "speller": None})
    record(a)
    record(b)
    make_exam(results, "12345678", [a, b])
    before = snapshot(results)
    said.clear()
    assert qgen("12345678", "--no-kokoro", "--dry-run") == 0
    out = capsys.readouterr().out
    assert snapshot(results) == before and said == [] and speech == []           # 不改任何檔、不念、不呼叫語音提供者
    talk_a = sum(1 for s in json.loads((a / "audio" / "takes.json").read_text())["slices"] if s["speaker"] == "A" and s["kind"] != "announce")
    assert "s1-a-0001：A af_bella → " in out and f"重錄 {talk_a} 片；在考卷 12345678" in out
    assert "s4-b-0001：略過（沒有 Kokoro 的對話聲音）" in out
    assert "--dry-run：只列出" in out and "exam results/sets/s1-a-0001 results/sets/s4-b-0001 --id 12345678" in out


def test_only_the_kokoro_role_is_rerecorded_and_old_takes_stay(results, said, speech, capsys):
    """只重錄換掉的角色：B 的片段一片都不念、選定的版本不變；A 的每一片多一版並選它，Kokoro 的舊版本留著、記下是誰念的。"""
    d = make_set(results, "s1-a-0001")
    record(d)
    old = {s["id"]: s for s in json.loads((d / "audio" / "takes.json").read_text())["slices"]}
    skeleton = (d / "skeleton.json").read_text()
    said.clear()
    assert qgen(d, "--no-kokoro") == 0
    out = capsys.readouterr().out
    new_a = json.loads((d / "voice.json").read_text())["A"]
    assert new_a["engine"] in ("breeze", "higgs") and category(new_a) == category(CAST["A"])
    assert json.loads((d / "voice.json").read_text())["B"] == CAST["B"] and (d / "skeleton.json").read_text() == skeleton
    assert speech == [("s1-a-0001", ("--compose", "--allow-resynth"))]
    a_talk = [i for i, s in old.items() if s["speaker"] == "A" and s["kind"] != "announce"]
    assert a_talk and {v for _, v, _, _ in said} == {new_a["id"]} and len(said) == len(a_talk)    # 只念 A 的片段，用新聲音
    now = {s["id"]: s for s in json.loads((d / "audio" / "takes.json").read_text())["slices"]}
    for i, s in now.items():
        if i in a_talk:
            assert len(s["takes"]) == 2 and s["selected"] == 2 and s["voice"] == new_a["id"]
            assert s["takes"][0] | {"voice": None} == old[i]["takes"][0] | {"voice": None}       # 舊版本原封不動，只補記 voice
            assert s["takes"][0]["voice"] == "af_bella" and s["takes"][0]["engine"] == "kokoro"
            assert (d / "audio" / s["takes"][0]["file"]).exists()
        else:
            assert s["takes"] == old[i]["takes"] and s["selected"] == old[i]["selected"]          # B 和旁白不動
    assert "recheck s1-a-0001" in out and "listen results/sets/s1-a-0001" in out
    said.clear()
    assert qgen(d, "--no-kokoro") == 0                                                              # 再跑一次：沒有要換的
    assert "略過（沒有 Kokoro 的對話聲音）" in capsys.readouterr().out and said == [] and len(speech) == 1


def test_stopped_halfway_records_the_rest_next_time(results, said, speech, capsys):
    """voice.json 寫好了但還沒錄（錄到一半停了）：再跑同一行會接著錄，不再重選聲音。"""
    d = make_set(results, "s1-a-0001")
    record(d)
    new, _ = swap_out(CAST, VOICES, 11)
    (d / "voice.json").write_text(json.dumps(new))
    assert qgen(d, "--no-kokoro", "--dry-run") == 0
    assert "聲音已經換好，接著重錄" in capsys.readouterr().out
    assert qgen(d, "--no-kokoro") == 0
    assert json.loads((d / "voice.json").read_text()) == new
    assert all(s["engine"] != "kokoro" for s in json.loads((d / "audio" / "takes.json").read_text())["slices"] if s["kind"] != "announce")


def test_avoids_voices_used_by_other_sections_of_the_same_exam(results, said, speech, capsys):
    """同一份考卷另一段已經用了某個聲音，換的時候避開它（同類還有別的可選時）。"""
    kokoro = {"A": BY_ID["bf_alice"], "speller": None}
    first = swap_out(kokoro, VOICES, 11)[0]["A"]
    a = make_set(results, "s4-a-0001", kokoro)
    b = make_set(results, "s2-b-0001", {"A": first, "speller": None})
    make_exam(results, "12345678", [b, a])
    record(a)
    assert qgen("12345678", "--no-kokoro", "--dry-run") == 0
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if x.startswith("s4-a-0001"))
    assert f"→ {first['id']}" not in line and "→ " in line


# ---- 還沒錄音的新題組：只換聲音 ----

def unrecorded_set(results, name="s1-new-0001", cast=CAST):
    """還沒錄音的新題組：抽籤到盲答都登記好（同 test_run.stamp_ready 前半），沒有 audio。"""
    import shutil

    from src.core.meta import _current_inputs, new_meta, read_set, save_meta, stamp
    from tests.test_run import FIX
    d = results / "sets" / name
    shutil.copytree(FIX / "set-sample", d)
    sk = json.loads((d / "skeleton.json").read_text(encoding="utf-8"))
    (d / "skeleton.json").write_text(json.dumps(dict(sk, cast=cast)), encoding="utf-8")
    content = load_content()
    set_ = read_set(d)
    meta = new_meta(d, set_["skeleton"])
    meta["inputs"] = _current_inputs(set_, content)
    for st, extra in [("skeleton", {}), ("paper", {}), ("plan", {"model": "m", "mode": "manual"}), ("script", {"model": "m", "mode": "manual"}),
                      ("validate", {"ok": True, "block": 0, "warn": 0}), ("blind", {"model": "m", "mode": "manual", "warnings": 0})]:
        stamp(meta, set_, st, extra)
    save_meta(d, meta, set_, None, content)
    return d


def chain(d):
    from src.core.meta import check_chain, load_meta, read_set
    return {o["stage"]: o["state"] for o in check_chain(load_meta(d), read_set(d), load_content())}


def test_unrecorded_set_only_gets_voice_json_and_run_records_as_usual(results, said, speech, capsys):
    """還沒錄音的新題組：只寫 voice.json（同類 Breeze／higgs，另一個角色不動）、不錄音；前面的步驟不會變成過期，run 照常往下錄。"""
    from tests.test_run import qgen as run_qgen
    d = unrecorded_set(results)
    skeleton, before = (d / "skeleton.json").read_text(), chain(d)
    snap = snapshot(results)
    assert qgen(d, "--no-kokoro", "--dry-run") == 0
    out = capsys.readouterr().out
    assert snapshot(results) == snap and "s1-new-0001：A af_bella → " in out and "還沒錄音：只換聲音，之後照常 run 錄音" in out
    assert qgen(d, "--no-kokoro") == 0
    out = capsys.readouterr().out
    v = json.loads((d / "voice.json").read_text())
    assert v["A"]["engine"] in ("breeze", "higgs") and category(v["A"]) == category(CAST["A"]) and v["B"] == CAST["B"]
    assert speech == [] and said == [] and not (d / "audio").exists() and (d / "skeleton.json").read_text() == skeleton
    assert f"run results/sets/{d.name} --text claude" in out
    assert chain(d) == before                                                      # 指紋鏈一點都沒變：voice.json 只算進錄音
    code, _, err = run_qgen("run", d, "--from", "speak", "--until", "speak", "--dry-run")
    assert code == 0 and "speak     要跑" in err
    assert qgen(d, "--no-kokoro") == 0 and "略過（沒有 Kokoro 的對話聲音）" in capsys.readouterr().out   # 再跑：不重選


@pytest.mark.parametrize("how", ["full.mp3", "meta"])
def test_old_recording_without_slice_record_is_still_skipped(results, said, speech, capsys, how):
    """已經錄過整段、沒有片段紀錄的舊題組不能只重錄一個角色：照舊略過，不當成新題組。"""
    from src.core.meta import load_meta, read_set, save_meta, stamp
    d = unrecorded_set(results)
    if how == "full.mp3":
        (d / "audio").mkdir()
        (d / "audio" / "full.mp3").write_bytes(b"x" * 100)
    else:
        meta = load_meta(d)
        stamp(meta, read_set(d), "speak")
        save_meta(d, meta, read_set(d))
    assert qgen(d, "--no-kokoro") == 0
    assert "略過（沒有片段紀錄" in capsys.readouterr().out and not (d / "voice.json").exists() and speech == []


def test_as_exam_makes_the_given_sets_avoid_each_other(results, said, speech, capsys):
    """--as-exam：還沒組成完整考卷的幾套當成同一份，換上的聲音互相避開，也避開沒換的角色。"""
    alice = {"A": BY_ID["bf_alice"], "speller": None}
    a, b = unrecorded_set(results, "s1-a-0001", alice), unrecorded_set(results, "s2-b-0001", alice)    # 同一個種子、同一類
    assert qgen(a, b, "--no-kokoro", "--dry-run") == 0
    picked = [x.split("→ ")[1].split("（")[0] for x in capsys.readouterr().out.splitlines() if "→" in x]
    assert len(picked) == 2 and picked[0] == picked[1]                              # 沒有 --as-exam：不知道是同一份，撞在一起
    keep = BY_ID[picked[0]]
    c = unrecorded_set(results, "s4-c-0001", {"A": keep, "speller": None})          # 第三套本來就用這個聲音（不換）
    assert qgen(a, b, c, "--no-kokoro", "--as-exam") == 0
    out = capsys.readouterr().out
    got = [json.loads((d / "voice.json").read_text())["A"] for d in (a, b)]
    assert len({v["id"] for v in got} | {keep["id"]}) == 3 and all(category(v) == category(BY_ID["bf_alice"]) for v in got)
    assert not (c / "voice.json").exists() and "--id" not in out                    # 預定的考卷沒有編號，不印 exam 重組指令
