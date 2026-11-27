"""混用模型錄音：script.json -> full.mp3 + timing.json + speech_check.json。
每個聲音照 content/voices.json 的 engine 分派給 Kokoro、Breeze、Higgs。分段、停頓、時間軸在 speech/common/。
用法：python make_audio.py <set_dir> <out_dir> [--pause 20] [--check 30] [--scenario 文字] [--no-asr]

作法分兩趟：第一趟照時間軸列出要念的每一段；接著照模型分批合成（一次只載入一個模型），
每段念完用 Whisper 聽，不合格就換亂數種子重念；第二趟用合成好的音訊排出整份錄音。"""
import argparse, hashlib, json, os, re, sys, time
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from check import best_take  # noqa: E402
from spoken import prep, say_numbers  # noqa: E402
from timeline import SR, block_groups, build, build_monologue, one_group, plan_groups, silence, split_turn, write  # noqa: E402

ANNOUNCER = {"id": "bm_george", "engine": "kokoro", "accent": "en-GB", "role": "announcer"}
MAX_CHARS = 230            # 一次念太長容易漏字，照句子切開
CHUNK_GAP, SPELL_BEFORE, SPELL_AFTER = 0.18, 0.35, 0.45
CACHE = HERE / "slice_cache"
DEFAULT_SCENARIO = "You will hear a conversation."


def chunks(text):
    out, cur = [], ""
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        if cur and len(cur) + len(s) + 1 > MAX_CHARS:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def trim(a, pad=0.05):
    """切掉前後的靜音。"""
    if not len(a):
        return a
    loud = np.flatnonzero(np.abs(a) > 0.02 * np.abs(a).max())
    if not len(loud):
        return a
    p = int(SR * pad)
    return a[max(loud[0] - p, 0): loud[-1] + p * 3]


def level(a, target=0.08):
    """音量調到差不多，兩個人才不會一大一小。"""
    rms = float(np.sqrt(np.mean(a ** 2))) if len(a) else 0
    return a if rms < 1e-5 else np.clip(a * min(target / rms, 8), -0.98, 0.98).astype(np.float32)


class Segment:
    """要念的一段：誰念（voice）、說話或拼字（kind）、念的文字（text）、檢查用的稿子（want）。
    read_as：稿子寫明的號碼念法（#310），只改送進引擎的文字，want 仍是逐字稿原文。"""
    def __init__(self, voice, kind, raw, read_as=None):
        self.voice, self.kind = voice, kind
        if kind == "spell":
            self.text, self.want = ", ".join(raw) + ".", raw
        else:
            t = prep(raw, read_as)
            self.text, self.want = (t if voice["engine"] == "kokoro" else say_numbers(t)), raw
        engine = ENGINE_CLASSES.get(voice["engine"])
        settings = engine.settings(voice) if hasattr(engine, "settings") else {}     # 語速、模型參數、參考錄音：改了就要重念
        self.key = hashlib.sha1(json.dumps([voice["engine"], voice["id"], voice.get("ref"), kind, self.text, settings], sort_keys=True).encode()).hexdigest()[:16]


def voices_for(cast):
    if not cast:
        sys.exit("這套題沒有選角；先跑 cast 再錄音")
    return {"announcer": ANNOUNCER, **{r: dict(cast[r], engine=cast[r].get("engine", "kokoro")) for r in ("A", "B") if cast.get(r)}}     # 一人獨白只有 A


def lay_out(script, groups, a, voices, fetch, progress=False):
    """排出整份錄音。fetch(Segment) 回傳那一段的音訊。"""
    def turn(text, speaker, read_as=None):
        out = []
        for kind, val in split_turn(text):
            if kind == "spell":
                out += [silence(SPELL_BEFORE), fetch(Segment(voices[speaker], "spell", val)), silence(SPELL_AFTER)]
            else:
                for c in chunks(val):
                    out += [fetch(Segment(voices[speaker], "say", c, read_as)), silence(CHUNK_GAP)]
        return np.concatenate(out[:-1] if len(out) > 1 else out)
    def announce(t):
        return fetch(Segment(voices["announcer"], "say", t))
    if getattr(a, "section", 1) != 1:
        return build_monologue(script, groups, a.section, a.scenario, a.pause, a.check, announce, turn, progress=progress)
    return build(script, groups, a.scenario, a.pause, a.check, announce, turn, progress=progress, first_question=getattr(a, "first_question", 1))


def synthesize(segments, hear, engines, log):
    """照模型分批合成。回傳 {key: 音訊}。hear 為 None 時不檢查、不重念。"""
    CACHE.mkdir(exist_ok=True)
    got = {}
    todo = {}
    for s in segments:
        f = CACHE / f"{s.key}.npy"
        if f.exists():
            got[s.key] = np.load(f)
            info = json.loads(f.with_suffix(".json").read_text()) if f.with_suffix(".json").exists() else {}
            log.append(dict(info, cached=True))
        else:
            todo.setdefault(s.voice["engine"], {})[s.key] = s
    for name in [e for e in engines if e in todo]:
        print(f"載入 {name} 模型，要念 {len(todo[name])} 段…", flush=True)
        eng = ENGINE_CLASSES[name]()
        try:
            for i, s in enumerate(todo[name].values(), 1):
                t0 = time.time()
                seeds = 1 if (name == "kokoro" or hear is None) else 3      # Kokoro 每次念的都一樣，重念沒有用
                def make(seed, s=s):
                    a = trim(eng.say(s.text, s.voice, seed))
                    return a, len(a) / SR
                take = best_take(make, hear or (lambda a: ""), s.kind, s.want, seeds, pace=name != "kokoro") if hear else {"audio": make(0)[0], "heard": "", "score": 0.0, "why": "沒檢查", "seed": 0, "tries": 1, "ok": True}
                audio = level(take["audio"])
                info = {"voice": s.voice["id"], "kind": s.kind, "text": s.text, "heard": take["heard"], "score": round(take["score"], 2),
                        "why": take["why"], "tries": take["tries"], "ok": take["ok"], "seconds": round(len(audio) / SR, 2)}
                np.save(CACHE / f"{s.key}.npy", audio)
                (CACHE / f"{s.key}.json").write_text(json.dumps(info, ensure_ascii=False))
                got[s.key] = audio
                log.append(info)
                print(f"  {name} {i}/{len(todo[name])} {'OK' if take['ok'] else '沒過'} 念了 {take['tries']} 次 {time.time() - t0:.0f}s | {s.text[:50]}", flush=True)
        finally:
            eng.close()
    return got


def whisper():
    import mlx_whisper

    def hear(a):
        n = int(len(a) * 16000 / SR)
        x = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32) if len(a) else a
        if len(x) < 3200:
            return ""
        return mlx_whisper.transcribe(x, path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language="en", verbose=None)["text"].strip()
    return hear


ENGINE_CLASSES = {}


def load_set(set_dir, section, first_question):
    """讀一套題組錄音要用的東西：逐字稿、聲音、題組分段。make_exam.py（合成完整考卷）共用。
    Section 1 的分段題號從 1 開始（位移交給 build 的 first_question）；其他 section 整場一組，題號直接從 first_question 開始。"""
    script = json.load(open(f"{set_dir}/script.json"))
    voice_file = Path(set_dir) / "voice.json"           # revoice 換過聲音就用它，否則用選角時的聲音
    voices = voices_for(json.load(open(voice_file)) if voice_file.exists() else json.load(open(f"{set_dir}/skeleton.json")).get("cast"))
    for r in [r for r in ("A", "B") if r in voices]:
        print(f"{r}：{voices[r]['id']}（{voices[r]['engine']}）", flush=True)
    strangers = sorted({t["speaker"] for t in script["turns"]} - set(voices))
    if strangers:
        sys.exit(f"逐字稿的說話者 {'、'.join(strangers)} 沒有選角")
    paper = json.load(open(f"{set_dir}/paper.json"))
    if "blocks" in paper:                       # 單選、配對（Section 2、3）：每個區塊一組，中間停下來看題
        groups = block_groups(paper, script, first_question)
    else:
        groups = plan_groups(f"{set_dir}/paper.json", script) if section == 1 else one_group(script, first_question)
    return script, voices, groups


def main():
    from engines import ENGINES, ORDER
    ENGINE_CLASSES.update(ENGINES)
    ap = argparse.ArgumentParser(); ap.add_argument("set_dir"); ap.add_argument("out_dir")
    ap.add_argument("--pause", type=float, default=20); ap.add_argument("--check", type=float, default=30)
    ap.add_argument("--scenario", default=DEFAULT_SCENARIO)
    ap.add_argument("--no-asr", action="store_true", help="不檢查、不重念（只用來快速試跑）")
    ap.add_argument("--section", type=int, default=1, help="雅思聽力的 section；不是 1 時整場不中斷（一人獨白）")
    ap.add_argument("--first-question", type=int, default=1, help="播報的題號從幾號開始（只有 section 不是 1 時用）")
    a = ap.parse_args()
    script, voices, groups = load_set(a.set_dir, a.section, a.first_question)
    segs = {}

    def collect(s):
        segs.setdefault(s.key, s)
        return silence(0.01)
    lay_out(script, groups, a, voices, collect)
    log = []
    got = synthesize(list(segs.values()), None if a.no_asr else whisper(), ORDER, log)

    def lookup(s):
        return got[s.key]
    os.makedirs(a.out_dir, exist_ok=True)
    audio, events = lay_out(script, groups, a, voices, lookup, progress=True)
    write(a.out_dir, script["set_id"], audio, events)
    bad = [x for x in log if not x.get("ok", True)]
    json.dump({"set_id": script["set_id"], "segments": len(log), "not_ok": len(bad), "retried": sum(1 for x in log if x.get("tries", 1) > 1), "log": log},
              open(f"{a.out_dir}/speech_check.json", "w"), indent=1, ensure_ascii=False)
    for x in bad:
        print(f"  沒過：{x['voice']} {x['why']} | {x['text'][:60]} -> {x['heard'][:60]}")
    print(f"ASR flagged segments: {len(bad)} / {len(log)}")


if __name__ == "__main__":
    main()
