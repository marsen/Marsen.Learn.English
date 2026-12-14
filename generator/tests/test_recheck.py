"""recheck（#329、#331、#356）：照現在的錄音檢查規則重新判。錄音不動、不呼叫 AI；只有語速、漏字扣分，重算後過門檻又沒有漏字的版本才改回通過。"""
import json
import os
from pathlib import Path

from src import recheck as rp
from src.cli import main
from src.core.listen import speech_check as check

TEN = "one two three four five six seven eight nine ten"          # 10 個字：2.5 秒 240 字／分、1.8 秒 333 字／分
LICENCE = "The year's on my driver's licence if you need it."       # #331 的例子：s1-car-0004 t8-4


def take(n, why, seconds, ok=False, score=0.2, key="k1", seed=0, heard=TEN, engine="breeze"):
    return {"n": n, "key": key, "file": None, "at": "2026-12-01T00:00:00Z", "engine": engine, "seed": seed, "heard": heard,
            "score": score, "why": why, "tries": 3, "ok": ok, "seconds": seconds}


def piece(sid, takes, key="k1", kind="say", text=TEN, selected=1, engine="breeze"):
    return {"id": sid, "turn": sid.rsplit("-", 1)[0], "kind": kind, "speaker": "A", "voice": "v", "engine": engine, "text": text, "key": key,
            "start": 0.0, "end": 1.0, "long": False, "selected": selected, "takes": takes}


def book(set_id):
    return {"version": 1, "set_id": set_id, "slicing": "sentence", "layout": {}, "slices": [
        piece("t1-1", [take(1, "語速 240 字／分", 2.5)], key="k1"),                                        # 舊上限判的：改回通過
        piece("t2-1", [take(1, "語速 333 字／分", 1.8, key="k2")], key="k2"),                              # 現在也超過：不動
        piece("t3-1", [take(1, "漏字 10%、語速 240 字／分", 2.5, score=0.3, key="k3",                       # 真的漏字：不動
                            heard="one two three four five six seven eight nine")], key="k3"),
        piece("t4-1", [take(1, "漏字 50%", 2.5, score=0.5, key="k4", heard="one two three four five")], key="k4"),
        piece("t5-1", [take(1, "字母不對", 2.5, score=1.0, key="k5", heard="B A")], key="k5", kind="spell", text="BAR"),
        piece("t6-1", [take(1, "語速 240 字／分", 2.5, key="old"), take(2, "", 2.4, ok=True, score=0.0, key="k6", seed=3)],
              key="k6", selected=2),                                                                          # 第 1 版是改稿前錄的：不動
        piece("t7-1", [take(1, "語速 240 字／分", 2.5, key="k7"), take(2, "語速 240 字／分", 2.5, key="k7", seed=3)],
              key="k7", selected=2),                                                                          # 同一句的兩版都改
        piece("t8-4", [take(1, "漏字 10%、語速 229 字／分", 2.62, score=0.3, key="k8", heard="The year's on my driver's license, if you need it."),
                       take(2, "漏字 10%、語速 316 字／分", 1.9, score=0.3, key="k8", seed=4, heard="The year's on my driver's license if you need it.")],
              key="k8", text=LICENCE, selected=2),                                                            # 拼法不算漏字：第 1 版改回通過，第 2 版還是太快
    ]}


def write(f, data):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.utime(f, (1_000_000_000, 1_000_000_000))


def results(tmp_path, monkeypatch):
    """results/sets 兩套（一套沒有片段紀錄）、一份完整考卷、錄音快取。"""
    root = tmp_path / "results"
    monkeypatch.setenv("QG_RESULTS", str(root))
    cache = tmp_path / "slice_cache"
    monkeypatch.setattr(rp, "POOLS", (tmp_path / "announce_cache", cache))
    b = book("s1-a-0001")
    d = root / "sets" / "s1-a-0001"
    write(d / "audio" / "takes.json", b)
    selected = [dict(rp._chosen(sl), slice=sl["id"], text=sl["text"]) for sl in b["slices"]]
    log = [dict(t, cached=True) for sl in b["slices"] for t in sl["takes"]]
    write(d / "audio" / "speech_check.json", {"set_id": "s1-a-0001", "segments": len(log), "not_ok": 6, "log": log, "selected": selected})
    (root / "sets" / "s1-old-0001").mkdir(parents=True)
    exam = root / "exams" / "12345678"
    write(exam / "exam.json", {"set_id": "12345678", "sections": [{"section": 1, "set_dir": "/somewhere/else/s1-a-0001"}]})
    write(exam / "audio" / "speech_check.json", {"set_id": "12345678", "not_ok": 2, "log": [
        {"key": "k1", "seed": 0, "why": "語速 240 字／分", "ok": False, "score": 0.2},
        {"key": "k3", "seed": 0, "why": "漏字 10%、語速 240 字／分", "ok": False, "score": 0.3}]})
    write(cache / "k1.json", {"key": "k1", "seed": 0, "why": "語速 240 字／分", "ok": False, "score": 0.2})
    write(cache / "k3.json", {"key": "k3", "seed": 0, "why": "漏字 10%、語速 240 字／分", "ok": False, "score": 0.3})
    return root, d, exam, cache


def snapshot(*roots):
    return {p: (p.read_bytes(), p.stat().st_mtime) for r in roots for p in sorted(Path(r).rglob("*")) if p.is_file()}


def takes_of(d):
    return {sl["id"]: sl["takes"] for sl in json.loads((d / "audio" / "takes.json").read_text())["slices"]}


def test_只有語速和漏字扣分才能重算():
    assert check.recheckable("語速 241 字／分")
    assert check.recheckable("語速 300 字／分、語速 90 字／分")
    assert check.recheckable("漏字 10%、語速 229 字／分")
    assert check.recheckable("漏字 20%")
    assert check.recheckable("漏字 20%、語速 248 字／分（不計）")   # Kokoro：語速只寫進說明、不扣分
    assert not check.recheckable("漏字 10%、大數字沒念對")
    assert not check.recheckable("字母不對")
    assert not check.recheckable("")
    assert not check.recheckable(None)


def test_重新判定只動照現在的規則會過而且沒有漏字的():
    sl = piece("t1-1", [])
    assert rp.rejudge(take(1, "語速 240 字／分", 2.5), sl) == {"score": 0.0, "why": "", "ok": True, "passes": True}
    assert rp.rejudge(take(1, "語速 333 字／分", 1.8), sl) == {"score": check.PACE_PENALTY, "why": "語速 333 字／分", "ok": False, "passes": False}
    assert rp.rejudge(take(1, "語速 80 字／分", 7.5), sl)["ok"] is False                           # 太慢還是太慢（下限 85，#348）
    assert rp.rejudge(take(1, "漏字 10%、語速 240 字／分", 2.5, score=0.3, heard="one two three four five six seven eight nine"), sl) == \
        {"score": 0.1, "why": "漏字 10%", "ok": False, "passes": True}                             # 還有漏字：過了門檻也不動
    two_of_13 = "one two three four five six seven eight nine ten eleven twelve thirteen"
    v = rp.rejudge(take(1, "漏字 15%", 6.0, score=0.15, heard=two_of_13.rsplit(" ", 2)[0]), piece("t1-1", [], text=two_of_13))
    assert v["score"] == 0.15 and v["passes"] is False                                         # 2/13 印成 15%，其實沒過門檻
    assert rp.rejudge(take(1, "漏字 10%、大數字沒念對", 2.5, score=1.0), sl) is None
    assert rp.rejudge(take(1, "", 2.5, ok=True, score=0.0), sl) is None                           # 通過的不看
    assert rp.rejudge(take(1, "語速 240 字／分", 2.5, key="old"), sl) is None                     # 改稿前錄的：不知道當時的稿子
    assert rp.rejudge(take(1, "語速 240 字／分", 2.5, heard=""), sl) is None                      # 沒有聽到的字就不能重算
    assert rp.rejudge(take(1, "語速 240 字／分", 0), sl) is None
    assert rp.rejudge(take(1, "語速 240 字／分", 2.5), piece("t1-1", [], kind="spell", text="BAR")) is None


def test_OK_聽成_Okay_的漏字重算後改回通過():
    """#356：s3-literature-0001 t10-1 的例子。"""
    want = "OK, I'll go along with that."
    sl = piece("t10-1", [], text=want)
    assert rp.rejudge(take(1, "漏字 17%", 1.8, score=0.17, heard="Okay, I'll go along with that."), sl) == \
        {"score": 0.0, "why": "", "ok": True, "passes": True}


def test_重新判定用的是錄音檢查同一個函式():
    """上限改了，這裡跟著變：用 check.PACE 的上限前後各算一次。"""
    hi = check.PACE[1]
    sl = piece("t1-1", [])
    at = 10 / (hi - 5) * 60
    over = 10 / (hi + 5) * 60
    assert rp.rejudge(take(1, f"語速 {hi - 5} 字／分", at), sl)["ok"] is True
    assert rp.rejudge(take(1, f"語速 {hi + 5} 字／分", over), sl)["ok"] is False


def test_dry_run_只列出不改任何檔(tmp_path, monkeypatch, capsys):
    root, d, exam, cache = results(tmp_path, monkeypatch)
    before = snapshot(root, cache)
    assert main(["recheck", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "t1-1 第 1 版：語速 240 字／分 → 通過" in out
    assert "t2-1 第 1 版：還是沒過（語速 333 字／分）" in out
    assert "t3-1 第 1 版：還有漏字，不動（漏字 10%）" in out
    assert "t8-4 第 1 版：漏字 10%、語速 229 字／分 → 通過" in out
    assert "t8-4 第 2 版：還是沒過（語速 316 字／分）" in out
    assert "選定版本沒過的片段 7 → 5" in out
    assert "沒有片段紀錄（一句一片之前錄的，略過）：s1-old-0001" in out
    assert "--dry-run" in out
    assert snapshot(root, cache) == before


def test_改回通過並同步檢查紀錄_錄音和修改時間不動(tmp_path, monkeypatch, capsys):
    root, d, exam, cache = results(tmp_path, monkeypatch)
    times = {p: p.stat().st_mtime for p in (d / "audio" / "takes.json", d / "audio" / "speech_check.json", exam / "audio" / "speech_check.json", cache / "k1.json")}
    assert main(["recheck"]) == 0
    assert "已寫入：題組 1 套" in capsys.readouterr().out
    t = takes_of(d)
    assert t["t1-1"][0]["ok"] is True and t["t1-1"][0]["why"] == "" and t["t1-1"][0]["score"] == 0.0
    assert t["t1-1"][0]["rechecked"]["was"] == {"score": 0.2, "why": "語速 240 字／分"}
    assert [x["ok"] for x in t["t7-1"]] == [True, True]
    assert t["t2-1"][0]["ok"] is False and "rechecked" not in t["t2-1"][0]                 # 現在也超過
    assert t["t3-1"][0]["ok"] is False and t["t3-1"][0]["why"] == "漏字 10%、語速 240 字／分"  # 真的漏字：不動
    assert [x["ok"] for x in t["t8-4"]] == [True, False]                                    # 拼法不算漏字；第 2 版還是太快
    assert t["t4-1"][0]["ok"] is False and t["t5-1"][0]["ok"] is False
    assert t["t6-1"][0]["ok"] is False                                                     # 改稿前錄的
    check_file = json.loads((d / "audio" / "speech_check.json").read_text())
    assert {x["slice"]: x["ok"] for x in check_file["selected"]} == {"t1-1": True, "t2-1": False, "t3-1": False, "t4-1": False, "t5-1": False, "t6-1": True, "t7-1": True, "t8-4": False}
    assert check_file["not_ok"] == 5
    assert sum(1 for x in check_file["log"] if x["ok"] is False) == 6
    e = json.loads((exam / "audio" / "speech_check.json").read_text())
    assert [x["ok"] for x in e["log"]] == [True, False] and e["not_ok"] == 1
    assert json.loads((cache / "k1.json").read_text())["ok"] is True
    assert json.loads((cache / "k3.json").read_text())["ok"] is False
    assert {p: p.stat().st_mtime for p in times} == times                              # 完整考卷不會因此被當成要重組


def test_再跑一次什麼都不改(tmp_path, monkeypatch, capsys):
    root, d, exam, cache = results(tmp_path, monkeypatch)
    assert main(["recheck"]) == 0
    before = snapshot(root, cache)
    assert main(["recheck"]) == 0
    assert "改回通過 0 版" in capsys.readouterr().out
    assert snapshot(root, cache) == before


def test_給完整考卷就處理它用到的題組_給編號或資料夾都可以(tmp_path, monkeypatch, capsys):
    root, d, exam, cache = results(tmp_path, monkeypatch)
    assert rp.targets(["12345678"]) == [d]
    assert rp.targets([str(exam)]) == [d]
    assert rp.targets(["s1-a-0001", str(d)]) == [d]
    assert rp.targets([str(root / "sets")]) == [d, root / "sets" / "s1-old-0001"]
    assert rp.targets([str(root / "exams")]) == [d]
    assert main(["recheck", "12345678"]) == 0
    assert takes_of(d)["t1-1"][0]["ok"] is True


def test_舊名_recheck_pace_照樣能用(tmp_path, monkeypatch, capsys):
    root, d, exam, cache = results(tmp_path, monkeypatch)
    assert main(["recheck-pace"]) == 0
    assert takes_of(d)["t1-1"][0]["ok"] is True


def test_用錯參數會說明(tmp_path, monkeypatch, capsys):
    results(tmp_path, monkeypatch)
    assert main(["recheck", "no-such-set"]) == 2 and "找不到" in capsys.readouterr().err
    assert main(["recheck", "--force"]) == 2 and "不認得的參數" in capsys.readouterr().err
