"""合成完整考卷的錄音：依序替每個 section 的題組排版面，接成一段，最後轉一次 mp3；時間軸直接算出來。
用法：python make_exam.py <exam.json> <out_dir> [--no-asr]
exam.json（由 python -m src exam 寫出）：
  {"set_id", "gap_seconds", "closing", "sections": [{"section", "set_dir", "first_question", "pause", "check", "scenario"}]}
排法、聲音全部沿用 make_audio.py：講話的片段用各題組資料夾裡選定的版本（#330），只有題號變了的播報句要重念（旁白共用 announce_cache）。
題組缺了講話的錄音（逐字稿改過還沒重錄、在別的工作目錄錄的）就停下說明，不在這裡念：念了也存不回題組（題組資料夾只讀不寫）。
時間軸的事件 id 加段落前綴（s1-intro、s4-t5），多一個 section 欄位；題號是整份考卷的題號。題組資料夾只讀不寫。
逐句換（#291）：題組有片段紀錄（audio/takes.json）就一句一片、用它選定的版本；沒有的舊題組照舊做法（230 字一段），快取才對得上。"""
import argparse, json, os, sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_audio as mk  # noqa: E402
from timeline import SR, silence, write  # noqa: E402


def load(manifest):
    """讀出每一段錄音要用的東西。"""
    plans = []
    for s in manifest["sections"]:
        script, voices, groups = mk.load_set(s["set_dir"], s["section"], s["first_question"])
        args = SimpleNamespace(section=s["section"], first_question=s["first_question"], pause=s["pause"], check=s["check"],
                               scenario=s.get("scenario") or mk.DEFAULT_SCENARIO)
        book = mk.Takes(Path(s["set_dir"]) / "audio")
        plans.append({"section": s["section"], "script": script, "voices": voices, "groups": groups, "args": args,
                      "book": book, "slicing": "sentence" if book.data else "chunk"})
    return plans


def compose(plans, fetch, gap_seconds=2, closing=None, progress=False):
    """照順序排出每一段，接成一段錄音。fetch(Segment) 回傳那一段的音訊。回傳 (音訊, 事件)。"""
    parts, events, pos = [], [], 0
    for i, p in enumerate(plans):
        if i:
            parts.append(silence(gap_seconds))
            pos += len(parts[-1])
        book = p.get("book")
        audio, evs = mk.lay_out(p["script"], p["groups"], p["args"], p["voices"], book.fetch(fetch) if book else fetch, progress=progress,
                                slicing=p.get("slicing", "chunk"))
        at = pos / SR
        events += [dict(e, id=f"s{p['section']}-{e['id']}", section=p["section"], start=round(e["start"] + at, 2), end=round(e["end"] + at, 2)) for e in evs]
        parts.append(audio)
        pos += len(audio)
    if closing:
        audio = fetch(mk.Segment(mk.ANNOUNCER, "say", closing))
        events.append({"type": "announce", "id": "exam-end", "text": closing, "start": round(pos / SR, 2), "end": round((pos + len(audio)) / SR, 2)})
        parts.append(audio)
    return np.concatenate(parts), events


def main():
    from engines import ENGINES, ORDER
    mk.ENGINE_CLASSES.update(ENGINES)
    ap = argparse.ArgumentParser(); ap.add_argument("manifest"); ap.add_argument("out_dir")
    ap.add_argument("--no-asr", action="store_true", help="不檢查、不重念（只用來快速試跑）")
    a = ap.parse_args()
    manifest = json.load(open(a.manifest))
    plans = load(manifest)
    gap, closing = manifest.get("gap_seconds", 2), manifest.get("closing")
    segs = {}

    def collect(s):
        segs.setdefault((s.key, None if mk.shared(s) else id(s.book)), s)     # 對話屬於各自的題組：同一句話在兩套題組各找各的
        return silence(0.01)
    compose(plans, collect, gap, closing)
    missing = [f"{s.book.dir.parent.name} {s.slice or s.text[:30]}" for s in segs.values() if not mk.shared(s) and not mk.stored(s)]
    if missing:
        print(f"這些題組的片段沒有錄音，先在題組重錄（run <題組> --from speak --force，只會念缺的）再組考卷：{'、'.join(missing[:12])}{' …' if len(missing) > 12 else ''}", flush=True)
        sys.exit(2)
    log = []
    got = mk.synthesize(list(segs.values()), None if a.no_asr else mk.whisper(), ORDER, log)
    os.makedirs(a.out_dir, exist_ok=True)
    audio, events = compose(plans, lambda s: got[s.key], gap, closing, progress=True)
    write(a.out_dir, manifest["set_id"], audio, events)
    bad = [x for x in log if not x.get("ok", True)]
    cached = sum(1 for x in log if x.get("cached"))
    json.dump({"set_id": manifest["set_id"], "segments": len(log), "cached": cached, "synthesized": len(log) - cached, "not_ok": len(bad), "log": log},
              open(f"{a.out_dir}/speech_check.json", "w"), indent=1, ensure_ascii=False)
    for x in bad:
        print(f"  沒過：{x['voice']} {x['why']} | {x['text'][:60]} -> {x['heard'][:60]}")
    print(f"cached segments: {cached} / {len(log)}; newly synthesized: {len(log) - cached}")
    print(f"ASR flagged segments: {len(bad)} / {len(log)}")


if __name__ == "__main__":
    main()
