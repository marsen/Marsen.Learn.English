"""run（orchestrator）的行為：只靠檔案判斷、停在該停的地方、不亂重做。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"


def qgen(*args):
    p = subprocess.run([sys.executable, "-m", "src", *map(str, args)], cwd=ROOT, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def without_ai_notes(content):
    """現在的題庫，但 Section 4 照 #405 以前的做法抽（筆記表用主題檔寫的）：拿掉考試設定的 notes_source。給測舊題組用。"""
    s4 = content["sections"]["4"]
    profile = {k: v for k, v in s4["profile"].items() if k != "notes_source"}
    return {**content, "sections": {**content["sections"], "4": {**s4, "profile": profile}}}


def plan_response(d):
    """假的 plan 回覆：骨架抽好值的題照用（#406），其他隨便填。"""
    sk = json.loads((d / "skeleton.json").read_text())
    return {"scenario": {"setting": "A desk.", "accent": "en-GB"},
            "values": [{"question_id": s["question_id"], "answer": s.get("value") or f"Alpha{i}", "accepted": [], **({"wrong_value": s.get("wrong_value") or f"Beta{i}"} if s["trap"] in ("self_correction", "distractor") else {}), "note": "n"} for i, s in enumerate(sk["slots"])]}


def test_bad_arguments(tmp_path):
    assert qgen("run")[0] == 2
    assert qgen("run", tmp_path / "x", "--from", "nope")[0] == 2
    assert qgen("run", tmp_path / "x", "--from", "script", "--until", "plan")[0] == 2
    code, _, err = qgen("run", tmp_path / "nothing", "--from", "plan")
    assert code == 1 and "先抽籤" in err


def test_draw_then_wait_for_ai_then_continue(tmp_path):
    d = tmp_path / "s1-run-0001"
    code, _, err = qgen("run", d, "--seed", "7", "--until", "plan")
    assert code == 3 and "▶ draw" in err and (d / "prompts" / "plan.md").exists()
    # 再跑一次：draw 已完成，不重抽；仍然等 plan 回覆
    skeleton = (d / "skeleton.json").read_bytes()
    code, _, err = qgen("run", d, "--seed", "999", "--until", "plan")
    assert code == 3 and "略過  已抽籤" in err and (d / "skeleton.json").read_bytes() == skeleton
    # 只看不做
    code, _, err = qgen("run", d, "--dry-run")
    assert code == 0 and not (d / "plan.json").exists()
    # 回覆放進來 → 套用，接著 paper 略過
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    code, _, err = qgen("run", d, "--until", "paper")
    assert code == 0 and "▶ plan  有新的回覆檔" in err and "paper     略過" in err and (d / "plan.json").exists()
    # 同一份回覆不會再套一次
    code, _, err = qgen("run", d, "--until", "paper")
    assert code == 0 and "plan      略過" in err
    # script 沒有回覆 → 停下來等
    code, _, err = qgen("run", d, "--until", "script")
    assert code == 3 and (d / "prompts" / "script.md").exists()


def test_stale_stops_and_force_archives(tmp_path):
    d = tmp_path / "s1-run-0002"
    qgen("run", d, "--seed", "7", "--until", "plan")
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    qgen("run", d, "--until", "paper")
    # 手動改 plan 沒 accept → plan 過期，run 要停下來，不能自己重做
    plan = json.loads((d / "plan.json").read_text())
    plan["answers"][0]["answer"] = "Changed"
    (d / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    code, _, err = qgen("run", d, "--until", "script")
    assert code == 1 and "plan      過期" in err and "--force" in err
    # accept 之後恢復
    assert qgen("accept", d, "plan", "--note", "手動改")[0] == 0
    code, _, err = qgen("run", d, "--until", "plan")
    assert code == 0 and "plan      略過" in err
    # --force：舊回覆改名保留、重新要回覆
    code, _, err = qgen("run", d, "--from", "plan", "--until", "plan", "--force")
    assert code == 3 and ".bak.json" in err
    assert not (d / "responses" / "plan.json").exists() and list((d / "responses").glob("plan.*.bak.json"))


def stamped_fixture(tmp_path, name="s1-fix-0001"):
    """一套所有階段都最新、有假錄音、只差審稿的題組。"""
    d = tmp_path / name
    shutil.copytree(FIX / "set-sample", d)
    from src.content import load_content
    return stamp_ready(d, load_content())


def stamp_ready(d, content):
    """把資料夾裡現有的題組檔案登記成每個階段都最新，並補上假錄音。"""
    from src.core.meta import _current_inputs, new_meta, read_set, save_meta, stamp
    set_ = read_set(d)
    meta = new_meta(d, set_["skeleton"])
    meta["inputs"] = _current_inputs(set_, content)           # 題庫現況當作抽籤當時的輸入
    for st, extra in [("skeleton", {}), ("paper", {}), ("plan", {"model": "m", "mode": "manual"}), ("script", {"model": "m", "mode": "manual"}),
                      ("validate", {"ok": True, "block": 0, "warn": 0}), ("blind", {"model": "m", "mode": "manual", "warnings": 0})]:
        stamp(meta, set_, st, extra)
    save_meta(d, meta, set_, None, content)
    script = json.loads((d / "script.json").read_text(encoding="utf-8"))
    events, t = [{"type": "announce", "id": "a1", "start": 0, "end": 3, "text": "x"}], 3.0
    for turn in script["turns"]:
        events.append({"type": "turn", "id": turn["id"], "start": t, "end": t + 2, "text": turn["text"], "speaker": turn["speaker"]})
        t += 2
    events.append({"type": "pause", "id": "p1", "start": t, "end": t + 20, "seconds": 20, "questions": [1], "group": 1})
    (d / "audio").mkdir(exist_ok=True)
    (d / "audio" / "timing.json").write_text(json.dumps({"set_id": d.name, "total_seconds": t + 20, "events": events}))
    (d / "audio" / "full.mp3").write_bytes(bytes(range(256)) * 80)
    set_ = read_set(d)                                         # 錄音寫好之後才登記，指紋才對得上
    stamp(meta, set_, "speak")
    save_meta(d, meta, set_, None, content)
    return d


def test_fixture_to_bundle(tmp_path):
    d = stamped_fixture(tmp_path)
    # 沒有人工審稿：run 不停下來，直接打包
    code, _, err = qgen("run", d, "--out", tmp_path / "out")
    assert code == 0 and (tmp_path / "out" / d.name / "set.json").exists()
    assert "review" not in json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    # 已登記的錄音 → 略過；錄音檔被換掉（內容變了）→ 要重錄（這裡只看判斷，不真的合成）
    code, _, err = qgen("run", d, "--from", "speak", "--until", "speak", "--dry-run")
    assert "speak     略過" in err
    (d / "audio" / "full.mp3").write_bytes(b"changed")
    code, _, err = qgen("run", d, "--from", "speak", "--until", "speak", "--dry-run")
    assert "speak     要跑" in err and "錄音檔被改過" in err
    code, _, err = qgen("run", d, "--from", "speak", "--until", "speak", "--dry-run", "--force")
    assert "speak     要跑" in err
    # 錄音不是最新就不能打包
    code, _, err = qgen("bundle", d, "--out", tmp_path / "out3")
    assert code == 1 and "錄音不是最新" in err
