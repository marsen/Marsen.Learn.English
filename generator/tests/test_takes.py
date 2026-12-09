"""逐句換（#291）：一句一片、片段編號、重錄一片、選版本、重新組合、完整考卷用新版本。用假的模型與假的 Whisper，不載入真的。"""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "speech" / "common"))
_spec = importlib.util.spec_from_file_location("takes_make_exam", ROOT / "speech" / "mixed" / "make_exam.py")
me = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(me)
mk = me.mk
# make_exam 用名字 import 同資料夾的 make_audio；載完把名字和路徑還回去，別的測試才不會拿錯（同 test_exam.py）
sys.modules.pop("make_audio", None)
sys.path.remove(str(ROOT / "speech" / "mixed"))

TURNS = [
    {"id": "t1", "speaker": "A", "text": "Can I have your name?"},
    {"id": "t2", "speaker": "B", "text": "It's Kim, K-I-M. I paid £480 for 16 people. Thanks."},
    {"id": "t3", "speaker": "A", "text": "Mr. Smith will call you. Goodbye."},
    {"id": "t4", "speaker": "B", "text": "R-O-E is the street."},
]
CAST = {"A": {"id": "af_bella", "engine": "kokoro", "accent": "en-US"},
        "B": {"id": "higgs-gb-m-old-1", "engine": "higgs", "ref": "gb-m-old-1", "accent": "en-GB"}, "speller": "B"}


def make_set(tmp_path, name="s1-x-0001"):
    d = tmp_path / name
    d.mkdir()
    (d / "script.json").write_text(json.dumps({"set_id": name, "turns": TURNS, "evidence": [{"question_id": "q1", "turn": "t2"}]}))
    (d / "skeleton.json").write_text(json.dumps({"cast": CAST}))
    (d / "paper.json").write_text(json.dumps({"rows": [{"parts": [{"text": "Name"}, {"blank": "q01"}]}]}))
    return d


def args():
    return SimpleNamespace(pause=1.0, check=1.0, scenario="You will hear a call.", section=1, first_question=1)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """假的模型：長度照字數，種子越大越長一點（新版本聽得出、量得出不同）；全部記在 said。寫檔不叫 ffmpeg。"""
    said = []

    class Fake:
        def __init__(self):
            self.name = type(self).__name__.lower()

        def say(self, text, voice, seed=0):
            said.append((self.name, voice["id"], text, seed))
            return np.ones(int(mk.SR * (0.4 * len(text.split()) + 0.05 * seed)), dtype=np.float32) * 0.1

        def close(self):
            pass
    monkeypatch.setattr(mk, "ENGINE_CLASSES", {n: type(n.capitalize(), (Fake,), {}) for n in ("kokoro", "breeze", "higgs")})
    monkeypatch.setattr(mk, "ANNOUNCE", tmp_path / "announce")
    monkeypatch.setattr(mk, "LEGACY", tmp_path / "legacy")

    def write(out_dir, set_id, audio, events):
        np.save(Path(out_dir) / "full.npy", audio)
        (Path(out_dir) / "full.mp3").write_bytes(audio.tobytes())
        (Path(out_dir) / "timing.json").write_text(json.dumps({"set_id": set_id, "total_seconds": round(len(audio) / mk.SR, 1), "events": events}))
    monkeypatch.setattr(mk, "write", write)
    return said


def record(d, hear=None):
    return mk.compose(d, d / "audio", args(), mk.Takes(d / "audio"), hear, ["kokoro", "breeze", "higgs"])


def book(d):
    return json.loads((d / "audio" / "takes.json").read_text())


def by_id(d):
    return {s["id"]: s for s in book(d)["slices"]}


def files(d):
    return {p.relative_to(d): p.read_bytes() for p in sorted((d / "audio").rglob("*")) if p.is_file()}


ORDER = ["kokoro", "breeze", "higgs"]


def test_every_sentence_is_one_slice_in_play_order_with_stable_ids(tmp_path, env):
    """AC-1、AC-2、AC-2a、AC-2b、AC-2c、AC-4：一句一片、拼字三片、序號接續、不產生空片、旁白同一套編號、每片一版且選定。"""
    d = make_set(tmp_path)
    record(d)
    sl = book(d)["slices"]
    ids = [s["id"] for s in sl]
    assert ids == ["intro-1", "look1-1", "now1-1", "t1-1", "t2-1", "t2-2", "t2-3", "t2-4", "t3-1", "t3-2", "t4-1", "t4-2", "end-1"]
    assert len(set(ids)) == len(ids)
    s = {x["id"]: x for x in sl}
    assert [s[i]["text"] for i in ("t2-1", "t2-2", "t2-3", "t2-4")] == ["It's Kim,", "K, I, M.", "I paid £480 for 16 people.", "Thanks."]
    assert [s[i]["kind"] for i in ("intro-1", "t2-1", "t2-2")] == ["announce", "say", "spell"]
    assert s["t3-1"]["text"] == "Mr. Smith will call you."                       # Mr. 後面不切
    assert [s["t4-1"]["kind"], s["t4-2"]["text"]] == ["spell", "is the street."]   # 拼字在句首：前面沒有空片
    assert s["t2-3"]["speaker"] == "B" and s["t2-3"]["voice"] == "higgs-gb-m-old-1" and s["t2-3"]["engine"] == "higgs" and s["t2-3"]["turn"] == "t2"
    starts = [x["start"] for x in sl]
    assert starts == sorted(starts) and all(x["end"] > x["start"] for x in sl)
    assert all(len(x["takes"]) == 1 and x["selected"] == 1 and x["takes"][0]["key"] == x["key"] for x in sl)
    timing = json.loads((d / "audio" / "timing.json").read_text())
    turns = {e["id"]: e for e in timing["events"] if e["type"] == "turn"}
    for x in sl:                                                                  # AC-3：輪的部分對得上 timing 的 turn id，片落在那一輪裡
        if x["turn"]:
            assert x["id"].startswith(x["turn"] + "-") and turns[x["turn"]]["start"] <= x["start"] and x["end"] <= turns[x["turn"]]["end"] + 0.01
    record(d)                                                                     # 重跑：編號不變、沒有多出版本
    assert [x["id"] for x in book(d)["slices"]] == ids and all(len(x["takes"]) == 1 for x in book(d)["slices"])


def test_pauses_are_not_slices_and_compose_without_changes_matches_recording(tmp_path, env):
    """AC-5a、沒換過任何一片：照紀錄重組出來的和一般錄音一模一樣；停頓不屬於任何一片。"""
    d = make_set(tmp_path)
    record(d)
    first = files(d)
    timing = json.loads((d / "audio" / "timing.json").read_text())
    pauses = [e for e in timing["events"] if e["type"] == "pause"]
    for p in pauses:
        assert not any(x["start"] < p["end"] and x["end"] > p["start"] for x in book(d)["slices"])
    env.clear()
    a = args()
    mk.compose(d, d / "audio", a, mk.book_for(d / "audio", a), None, ORDER, allow_resynth=False)
    assert env == [] and {k: v for k, v in files(d).items() if k.name != "speech_check.json"} == {k: v for k, v in first.items() if k.name != "speech_check.json"}


def test_retake_one_slice_makes_a_new_take_with_new_seeds_and_nothing_else_is_said(tmp_path, env, capsys):
    """story 08 AC-1、AC-2、AC-2a、AC-4、AC-7：多一版、舊版還在、其他片不重念、換種子、預設選新版、時間軸跟著對。"""
    d = make_set(tmp_path)
    hear_ok = lambda a: "I paid four hundred and eighty pounds for sixteen people."   # noqa: E731
    record(d, hear=lambda a: "")
    before = by_id(d)
    t_before = json.loads((d / "audio" / "timing.json").read_text())
    env.clear()
    mk.retake(d, d / "audio", args(), "t2-3", hear_ok, ORDER)
    assert [x[2] for x in env] == ["I paid four hundred and eighty pounds for sixteen people."]       # 只念這一片
    assert [x[3] for x in env] == [3]                                                                  # 第 2 版從種子 3 開始（第 1 版用過 0～2）
    s = by_id(d)["t2-3"]
    assert [t["n"] for t in s["takes"]] == [1, 2] and s["selected"] == 2
    assert s["takes"][1]["seed"] == 3 and s["takes"][1]["ok"] and s["takes"][1]["heard"].startswith("I paid")
    assert (d / "audio" / s["takes"][0]["file"]).exists() and (d / "audio" / s["takes"][1]["file"]).exists()
    assert s["takes"][0]["file"] == "takes/t2-3/1.npy" and s["takes"][1]["file"] == "takes/t2-3/2.npy"        # #330：每一版都在題組資料夾
    grow = (s["end"] - s["start"]) - (before["t2-3"]["end"] - before["t2-3"]["start"])
    assert grow == pytest.approx(0.15, abs=0.02)
    after = by_id(d)
    assert after["t2-4"]["start"] == pytest.approx(before["t2-4"]["start"] + grow, abs=0.02)            # 後面的片跟著位移
    assert after["t2-1"]["start"] == before["t2-1"]["start"]
    t_after = json.loads((d / "audio" / "timing.json").read_text())
    assert t_after["events"][-1]["end"] == pytest.approx(t_before["events"][-1]["end"] + grow, abs=0.02)
    env.clear()
    mk.retake(d, d / "audio", args(), "t2-3", hear_ok, ORDER)
    assert [x[3] for x in env] == [6] and by_id(d)["t2-3"]["selected"] == 3                            # 第 3 版又換一組
    assert "第 3 版：通過" in capsys.readouterr().out


def test_retake_that_never_passes_keeps_the_best_try_and_marks_it(tmp_path, env):
    """story 08 AC-2a：Higgs 最多 3 次；都沒過用分數最好的一次（不是最後一次），標檢查沒過。"""
    d = make_set(tmp_path)
    record(d)

    def hear(a):                    # 種子 4 念的那次（10 個字＋0.2 秒）聽到一半，其他什麼都沒聽到
        return "I paid four hundred" if abs(len(a) / mk.SR - (0.4 * 10 + 0.05 * 4)) < 0.02 else ""
    env.clear()
    mk.retake(d, d / "audio", args(), "t2-3", hear, ORDER)
    assert [x[3] for x in env] == [3, 4, 5]
    t = by_id(d)["t2-3"]["takes"][-1]
    assert t["seed"] == 4 and t["ok"] is False and t["tries"] == 3 and by_id(d)["t2-3"]["selected"] == 2


def test_pick_switches_back_without_deleting_and_spelling_slices_are_separate(tmp_path, env):
    """story 08 AC-4、AC-10a：選回第 1 版，組出來和原本一樣；第 2 版還在。拼字那片自己重錄，前後兩片不重念。"""
    d = make_set(tmp_path)
    record(d)
    original = np.load(d / "audio" / "full.npy")
    mk.retake(d, d / "audio", args(), "t2-2", None, ORDER)
    assert [x[2] for x in env[-1:]] == ["K, I, M."]
    assert not np.array_equal(np.load(d / "audio" / "full.npy"), original)
    env.clear()
    mk.pick(d, d / "audio", args(), "t2-2", 1, None, ORDER)
    assert env == [] and by_id(d)["t2-2"]["selected"] == 1 and len(by_id(d)["t2-2"]["takes"]) == 2
    assert np.array_equal(np.load(d / "audio" / "full.npy"), original)
    mk.pick(d, d / "audio", args(), "t2-2", 2, None, ORDER)
    assert by_id(d)["t2-2"]["selected"] == 2


@pytest.mark.parametrize("call, says", [
    (lambda d: mk.retake(d, d / "audio", args(), "t9-1", None, ORDER), "沒有這一片"),
    (lambda d: mk.retake(d, d / "audio", args(), "intro-1", None, ORDER), "旁白"),
    (lambda d: mk.retake(d, d / "audio", args(), "t1-1", None, ORDER), "Kokoro"),
    (lambda d: mk.pick(d, d / "audio", args(), "t2-3", 5, None, ORDER), "沒有第 5 版"),
    (lambda d: mk.pick(d, d / "audio", args(), "t9-1", 1, None, ORDER), "沒有這一片"),
])
def test_wrong_slice_or_take_says_so_and_changes_nothing(tmp_path, env, call, says):
    """story 08 AC-11；旁白、Kokoro 第一版不支援重錄。"""
    d = make_set(tmp_path)
    record(d)
    before = files(d)
    env.clear()
    with pytest.raises(mk.Stop, match=says):
        call(d)
    assert files(d) == before and env == []


def test_missing_cache_stops_before_saying_anything_unless_allowed(tmp_path, env):
    """重新組合前檢查：其他片缺快取就停下說明，不自動重念；--allow-resynth 才念。"""
    d = make_set(tmp_path)
    record(d)
    (d / "audio" / by_id(d)["t3-1"]["takes"][0]["file"]).unlink()
    before = files(d)
    env.clear()
    with pytest.raises(mk.Stop, match="t3-1"):
        mk.retake(d, d / "audio", args(), "t2-3", None, ORDER)
    assert env == [] and files(d) == before
    mk.retake(d, d / "audio", args(), "t2-3", None, ORDER, allow_resynth=True)
    assert sorted(x[2] for x in env) == sorted(["I paid four hundred and eighty pounds for sixteen people.", "Mr. Smith will call you."])


def test_old_set_without_slice_record_is_not_supported(tmp_path, env):
    d = make_set(tmp_path)
    (d / "audio").mkdir()
    with pytest.raises(mk.Stop, match="舊題組"):
        mk.retake(d, d / "audio", args(), "t2-3", None, ORDER)


def test_changed_text_does_not_use_the_old_take(tmp_path, env, capsys):
    """新增 AC：文字變了（Segment.key 不同）→ 不用舊的選定版本並印警告；舊版本留著但不能選。"""
    d = make_set(tmp_path)
    record(d)
    mk.retake(d, d / "audio", args(), "t2-3", None, ORDER)
    turns = [dict(t) for t in TURNS]
    turns[1]["text"] = "It's Kim, K-I-M. I paid £490 for 16 people. Thanks."
    (d / "script.json").write_text(json.dumps({"set_id": d.name, "turns": turns, "evidence": [{"question_id": "q1", "turn": "t2"}]}))
    capsys.readouterr()
    env.clear()
    record(d)
    assert "t2-3 的文字或聲音變了，不用選定的第 2 版" in capsys.readouterr().out
    assert [x[2] for x in env] == ["I paid four hundred and ninety pounds for sixteen people."]
    s = by_id(d)["t2-3"]
    assert [t["n"] for t in s["takes"]] == [1, 2, 3] and s["selected"] == 3 and s["text"] == "I paid £490 for 16 people."
    with pytest.raises(mk.Stop, match="改之前"):
        mk.pick(d, d / "audio", args(), "t2-3", 2, None, ORDER)


def test_exam_uses_the_selected_take_and_old_sets_keep_the_old_chunks(tmp_path, env):
    """story 08 AC-9：重跑 exam 時考卷用新版本；沒有片段紀錄的舊題組照舊做法排（快取才對得上）。"""
    d = make_set(tmp_path)
    record(d)
    mk.retake(d, d / "audio", args(), "t2-3", None, ORDER)
    retaken = by_id(d)["t2-3"]
    plan = {"section": 1, "set_dir": str(d), "first_question": 1, "pause": 1.0, "check": 1.0, "scenario": "You will hear a call."}
    asked = []

    def fetch(s):
        asked.append((s.slice, s.text))
        return np.ones(int(mk.SR * 0.4 * len(s.text.split())), dtype=np.float32) * 0.1
    audio, events = me.compose(me.load({"sections": [plan]}), fetch)
    assert ("t2-3", "I paid four hundred and eighty pounds for sixteen people.") not in asked        # 用的是選定的第 2 版
    span = next(e for e in events if e["id"] == "s1-t2")
    assert span["end"] - span["start"] > 0.4 * 9 + 0.1                                               # 第 2 版比較長
    assert retaken["selected"] == 2
    (d / "audio" / "takes.json").unlink()                                                             # 舊題組
    asked.clear()
    me.compose(me.load({"sections": [plan]}), fetch)
    assert ("t2-3", "I paid four hundred and eighty pounds for sixteen people. Thanks.") in asked     # 舊做法：併成一段


def test_command_line(tmp_path, env, monkeypatch):
    """make_audio.py 的指令：一般錄音寫出片段紀錄；用錯結束碼 2、什麼都不改。"""
    d = make_set(tmp_path)
    mk.main([str(d), str(d / "audio"), "--no-asr", "--pause", "1", "--check", "1"])
    assert book(d)["layout"]["pause"] == 1.0 and len(book(d)["slices"]) == 13
    before = files(d)
    with pytest.raises(SystemExit) as e:
        mk.main([str(d), str(d / "audio"), "--no-asr", "--retake", "intro-1"])
    assert e.value.code == 2 and files(d) == before
    mk.main([str(d), str(d / "audio"), "--no-asr", "--retake", "t2-3"])                # 排法沿用紀錄裡的（pause 1），不是預設的 20
    assert json.loads((d / "audio" / "timing.json").read_text())["events"][2]["seconds"] == 1.0


@pytest.mark.parametrize("text, want", [
    ("See St. Mary's. Good.", ["See St. Mary's.", "Good."]),
    ("Take bus A. Then walk.", ["Take bus A.", "Then walk."]),
    ("I met J. K. Rowling. She waved.", ["I met J. K. Rowling.", "She waved."]),
    ("It's No. 5 on the list. Thanks.", ["It's No. 5 on the list.", "Thanks."]),
    ("Mr. Smith will call. Dr. Lee too.", ["Mr. Smith will call.", "Dr. Lee too."]),
    ("Was it me or I. Then we left.", ["Was it me or I.", "Then we left."]),
    # Marsen 現有逐字稿（review 20261205）：以前漏切成一片的
    ("Ha, no. I grew up in Ohio, but I married a Leeds guy and never left. So, um, what I'm after is something temporary, and part-time, at least for now. "
     "I'm kind of easing into a whole new direction.", 4),
    ("Yes, we're on vacation, my husband and I. We're from Ohio, and we've been having a wonderful time, apart from the rain. "
     "But, well, I've lost something, and I'm kind of upset about it. I have a picture of it on my phone, if that helps.", 4),
    ("It's August 28th. Oh, no, sorry, what am I saying? That's my sister's. Mine's August 23rd.",
     ["It's August 28th.", "Oh, no, sorry, what am I saying?", "That's my sister's.", "Mine's August 23rd."]),
    ("Yes, let's. We ended up with 212 responses, which is far more than I'd hoped for.", 2),
    ("Well, the shopkeepers were anxious about the short season, but that was exactly what I'd predicted, so it was no surprise at all. "
     "The real shock was the under-25s. They were the group keenest on putting a cap on how many people come in each summer.", 3),
    ("Now, in last year's exam a surprising number of students wrote that bees carry seeds around. They don't. Seeds are what the plant produces.", 3),
    ("Children who share a house with dogs from infancy turn out to have fewer allergies than those who don't. That's probably because they carry bacteria.", 2),
])
def test_sentences_split_at_real_sentence_ends_only(text, want):
    got = mk.sentences(text)
    assert (len(got) if isinstance(want, int) else got) == want
    assert " ".join(got) == text


def test_missing_take_file_stops_and_is_never_said_again(tmp_path, env):
    """story 08 AC-4a（#330 起第 1 版也在題組資料夾）：選定版本的檔案不見了就停下，不自己重念；其他片的重錄、重組也不會偷偷重念它。"""
    d = make_set(tmp_path)
    record(d)
    mk.retake(d, d / "audio", args(), "t2-3", None, ORDER)
    (d / "audio" / "takes" / "t2-3" / "1.npy").unlink()
    env.clear()
    with pytest.raises(mk.Stop, match="第 1 版的錄音檔不見了"):
        mk.pick(d, d / "audio", args(), "t2-3", 1, None, ORDER)
    mk.pick(d, d / "audio", args(), "t2-3", 2, None, ORDER)                  # 第 2 版還在：照樣能選、組
    assert env == []
    (d / "audio" / "takes" / "t2-3" / "2.npy").unlink()
    before = files(d)
    with pytest.raises(mk.Stop, match="t2-3"):
        mk.pick(d, d / "audio", args(), "t2-2", 1, None, ORDER)
    assert env == [] and files(d) == before


def test_dialog_lives_in_the_set_folder_and_only_announcements_are_shared(tmp_path, env):
    """#330：對話、拼字的每一片存在題組資料夾 takes/<片段編號>/<n>.npy；旁白不存在題組裡，放共用的 announce_cache；舊共用池不寫。"""
    d = make_set(tmp_path)
    record(d)
    for s in book(d)["slices"]:
        f = s["takes"][0]["file"]
        if s["kind"] == "announce":
            assert f is None and (mk.ANNOUNCE / f"{s['key']}.npy").exists()
        else:
            assert f == f"takes/{s['id']}/1.npy" and (d / "audio" / f).exists() and not (mk.ANNOUNCE / f"{s['key']}.npy").exists()
    assert not mk.LEGACY.exists()
    other = make_set(tmp_path, "s1-y-0001")                     # 另一套同樣的對話：旁白命中共用池，對話自己念
    env.clear()
    record(other)
    assert env and all(v != "bm_george" for _, v, *_ in env)


def test_set_recorded_before_the_move_composes_the_same_and_moves_itself(tmp_path, env):
    """#330 搬移前錄的題組（片段的錄音在舊共用池、紀錄沒有 file）：照樣組得一模一樣、不重念；選定的版本順便複製進題組資料夾，位元組相同。"""
    d = make_set(tmp_path)
    record(d)
    original = np.load(d / "audio" / "full.npy")
    data = book(d)
    mk.LEGACY.mkdir()
    for s in data["slices"]:                                   # 改回 #330 之前的樣子
        for t in s["takes"]:
            if t["file"]:
                (d / "audio" / t["file"]).rename(mk.LEGACY / f"{t['key']}.npy")
                t["file"] = None
    (d / "audio" / "takes.json").write_text(json.dumps(data))
    env.clear()
    a = args()
    mk.compose(d, d / "audio", a, mk.book_for(d / "audio", a), None, ORDER, allow_resynth=False)
    assert env == [] and np.array_equal(np.load(d / "audio" / "full.npy"), original)
    for s in book(d)["slices"]:
        if s["kind"] != "announce":
            f = d / "audio" / s["takes"][0]["file"]
            assert f.read_bytes() == (mk.LEGACY / f"{s['key']}.npy").read_bytes()
