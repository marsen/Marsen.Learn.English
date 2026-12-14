"""#327 整個角色換聲音：只換一個角色、只重錄它的片段，舊聲音的錄音留著、換回來不重念；試聽念這個角色自己的一句。
用假的模型、不載入 Whisper（同 test_takes.py、test_no_kokoro.py），不會真的跑語音模型。"""
import json

import pytest

from src.core.cast import role_candidates
from src.role_voice import audition_parts, roles_view
from tests import test_no_kokoro as nk
from tests.test_no_kokoro import BY_ID, VOICES, make_exam, make_set, qgen, record, snapshot, unrecorded_set
from tests.test_takes import args, mk
from tests.test_takes import env as _fake_models  # noqa: F401 — fixture：假的模型

A0, B0 = BY_ID["breeze-gb-m-middle-1"], BY_ID["higgs-gb-m-old-1"]
CAST = {"A": A0, "B": B0, "speller": "B"}


results, speech = nk.results, nk.speech          # fixture：暫存的 results、假的語音提供者（同 test_no_kokoro.py）


@pytest.fixture
def said(_fake_models):  # noqa: F811 — 參數是 fixture 的名字
    return _fake_models


def category(v):
    return v["accent"], v["gender"], v["age"]


def slices(d):
    return {s["id"]: s for s in json.loads((d / "audio" / "takes.json").read_text())["slices"]}


def talk(d, role):
    return [i for i, s in slices(d).items() if s["speaker"] == role and s["kind"] != "announce"]


def other_voice(role_voice, cast=CAST, role="A"):
    return next(v for v in role_candidates(cast, role, VOICES) if v["id"] != role_voice["id"])


# ---- 能換成哪些聲音 ----

def test_candidates_are_the_same_kind_and_never_sound_like_the_other_role():
    """同口音、同性別、同年齡（含現在的聲音）；拼字的角色只列能拼字的；不和另一個角色同一個聲音或同一段參考錄音；不列 Kokoro。"""
    for role in ("A", "B"):
        got = role_candidates(CAST, role, VOICES)
        assert CAST[role] in got and len(got) > 1
        assert all(category(v) == category(CAST[role]) and v["engine"] != "kokoro" for v in got)
    assert all(v["can_spell"] for v in role_candidates(CAST, "B", VOICES))
    twin = {"A": BY_ID["breeze-gb-m-middle-2"], "B": BY_ID["higgs-gb-m-middle-1"], "speller": None}
    got = [v["id"] for v in role_candidates(twin, "A", VOICES)]
    assert "breeze-gb-m-middle-2" in got
    assert "higgs-gb-m-middle-1" not in got and "breeze-gb-m-middle-1" not in got        # B 用的聲音、同一段參考錄音（gb-m-middle-1）仿的都不列


def test_listing_shows_each_voice_and_changes_nothing(results, said, speech, capsys):
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    before = snapshot(results)
    assert qgen(d, "--role", "A") == 0
    out = capsys.readouterr().out
    assert snapshot(results) == before and speech == []
    n = len(talk(d, "A"))
    assert f"{A0['id']}（breeze，能拼字）：目前的聲音" in out and f"換上要錄 {n} 片" in out


def test_wrong_role_or_voice_is_refused(results, said, speech, capsys):
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    before = snapshot(results)
    assert qgen(d, "--role", "C") == 2 and "角色只有 A、B" in capsys.readouterr().err
    assert qgen(d, "--role", "A", "--to", B0["id"]) == 2 and "不能當 A" in capsys.readouterr().err      # 另一類（年齡不同）
    assert qgen(d, "--role", "A", "--to", A0["id"]) == 0 and "沒有要換的" in capsys.readouterr().out    # 已經是它
    assert snapshot(results) == before and speech == []


# ---- 換聲音、換回來 ----

def test_only_this_role_is_rerecorded_and_switching_back_says_nothing(results, said, speech, capsys):
    """AC-1、AC-3：只念 A 的片段（用新聲音），B 和旁白的版本一個都不動；換回原本的聲音一片都不念，錄音和原本一模一樣。"""
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    old, full = slices(d), (d / "audio" / "full.mp3").read_bytes()
    x = other_voice(A0)
    said.clear()
    assert qgen(d, "--dry-run", "--role", "A", "--to", x["id"]) == 0 and said == [] and speech == []
    assert f"重錄 {len(talk(d, 'A'))} 片" in capsys.readouterr().out
    assert qgen(d, "--role", "A", "--to", x["id"]) == 0
    v = json.loads((d / "voice.json").read_text())
    assert v["A"] == x and v["B"] == B0 and v["speller"] == "B"
    assert {voice for _, voice, _, _ in said} == {x["id"]} and len(said) == len(talk(d, "A"))
    now = slices(d)
    for i, s in now.items():
        if i in talk(d, "A"):
            assert [t["n"] for t in s["takes"]] == [1, 2] and s["selected"] == 2
            assert s["takes"][0]["voice"] == A0["id"] and s["takes"][1]["voice"] == x["id"]       # 舊版本補記、新版本錄的時候就記
        else:
            assert s["takes"] == old[i]["takes"] and s["selected"] == old[i]["selected"]
    events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()] if (d / "events.jsonl").exists() else []
    said.clear()
    assert qgen(d, "--role", "A", "--to", A0["id"]) == 0                                             # 換回來
    assert said == []                                                                                 # 一片都不念
    back = slices(d)
    assert all(back[i]["selected"] == 1 and len(back[i]["takes"]) == 2 for i in talk(d, "A"))       # 選回原本那一版，不多一版
    assert (d / "audio" / "full.mp3").read_bytes() == full
    assert events == [] or events[-1]["step"] == "revoice"


def test_switching_back_picks_the_take_chosen_before(results, said, speech, capsys):
    """逐句挑過的版本也留著：X 下重錄過的那片，換走再換回 X，選回重錄的那一版。"""
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    x = other_voice(A0)
    assert qgen(d, "--role", "A", "--to", x["id"]) == 0
    one = talk(d, "A")[0]
    mk.retake(d, d / "audio", args(), one, None, ["kokoro", "breeze", "higgs"])
    chosen = slices(d)[one]["selected"]
    assert chosen == 3
    assert qgen(d, "--role", "A", "--to", A0["id"]) == 0 and slices(d)[one]["selected"] == 1
    said.clear()
    assert qgen(d, "--role", "A", "--to", x["id"]) == 0
    assert said == [] and slices(d)[one]["selected"] == chosen and len(slices(d)[one]["takes"]) == 3


def test_unrecorded_set_only_writes_voice_json(results, said, speech, capsys):
    d = unrecorded_set(results, cast=CAST)
    x = other_voice(A0)
    assert qgen(d, "--role", "A", "--to", x["id"]) == 0
    assert json.loads((d / "voice.json").read_text())["A"] == x and speech == [] and said == []
    assert "只寫了 voice.json" in capsys.readouterr().out


def test_exam_member_prints_the_rebuild_command(results, said, speech, capsys):
    """AC-4：換的是完整考卷的一段，印出照原編號重組的指令（工作室看段的錄音比成品新，顯示要重新打包）。"""
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    make_exam(results, "12345678", [d])
    assert qgen(d, "--role", "A", "--to", other_voice(A0)["id"]) == 0
    assert "exam results/sets/s1-a-0001 --id 12345678" in capsys.readouterr().out


# ---- 試聽 ----

def test_audition_is_one_sentence_of_this_role_plus_a_spelling_for_the_speller():
    book = {"slices": [
        {"id": "intro-1", "kind": "announce", "speaker": "announcer", "text": "You will hear a long call about a trip to the coast.", "takes": []},
        {"id": "t1-1", "kind": "say", "speaker": "A", "text": "Hello.", "takes": []},
        {"id": "t1-2", "kind": "say", "speaker": "A", "text": "Thanks for calling the Riverside booking office today, how can I help?", "takes": []},
        {"id": "t2-1", "kind": "say", "speaker": "B", "text": "It's Kim,", "takes": []},
        {"id": "t2-2", "kind": "spell", "speaker": "B", "text": "K, I, M.", "takes": []},
        {"id": "t2-3", "kind": "say", "speaker": "B", "text": "I paid for sixteen people.", "takes": []},
    ]}
    assert audition_parts(book, "A", False) == [["say", "Thanks for calling the Riverside booking office today, how can I help?"]]
    assert audition_parts(book, "B", True) == [["say", "I paid for sixteen people."], ["spell", ["K", "I", "M"]]]   # 沒有 8 字以上：最長的一句
    assert audition_parts(book, "B", False) == [["say", "I paid for sixteen people."]]


def test_audition_writes_a_sample_and_studio_lists_it(results, said, monkeypatch, capsys):
    """AC-2：每個候選都能試聽；用這個聲音念，存在 audio/auditions/<聲音>.npy，不進片段紀錄；studio 的 roles 標出來。"""
    d = make_set(results, "s1-a-0001", CAST)
    record(d)
    book = (d / "audio" / "takes.json").read_text()
    calls = []

    def synthesize(set_dir, out_dir, extra=(), **_):
        calls.append(extra[0])
        mk.audition(out_dir, json.loads(extra[1]))
        return {}
    import src.role_voice as rv
    monkeypatch.setattr(rv, "get_speech_provider", lambda name: {"synthesize": synthesize})
    x = other_voice(B0, role="B")
    said.clear()
    from src.cli import main
    assert main(["audition", str(d), "B", x["id"]]) == 0
    assert calls == ["--audition"] and {v for _, v, _, _ in said} == {x["id"]}
    assert [t for _, _, t, _ in said][-1] == "K, I, M."                                # 拼字的角色：多念一段拼字
    assert (d / "audio" / "auditions" / f"{x['id']}.npy").exists() and (d / "audio" / "takes.json").read_text() == book
    assert main(["audition", str(d), "B", A0["id"]]) == 2                               # 不是 B 能換的聲音
    rows = {r["role"]: r for r in roles_view(d, VOICES)}
    cands = {c["id"]: c for c in rows["B"]["candidates"]}
    assert cands[x["id"]]["audition"] is True and cands[B0["id"]]["current"] is True and cands[B0["id"]]["todo"] == 0
    assert cands[x["id"]]["todo"] == len(talk(d, "B")) and rows["B"]["speller"] is True and rows["A"]["speller"] is False


def test_studio_lists_roles_per_section_of_an_exam(results, said, capsys):
    """完整考卷：每一段的角色各一列，記是哪一段（換的是那一段的題組）。"""
    from src.cli import main
    a = make_set(results, "s1-a-0001", CAST)
    b = make_set(results, "s4-b-0001", {"A": BY_ID["breeze-gb-m-middle-2"], "speller": None})
    record(a)
    record(b)
    make_exam(results, "12345678", [a, b])
    capsys.readouterr()
    assert main(["studio", "12345678"]) == 0
    rows = json.loads(capsys.readouterr().out)["roles"]
    assert [(r["section"], r["role"]) for r in rows] == [(1, "A"), (1, "B"), (2, "A")]
    assert rows[2]["voice"]["id"] == "breeze-gb-m-middle-2" and rows[2]["candidates"]
