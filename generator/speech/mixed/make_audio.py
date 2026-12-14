"""混用模型錄音：script.json -> full.mp3 + timing.json + speech_check.json + takes.json。
每個聲音照 content/voices.json 的 engine 分派給 Kokoro、Breeze、Higgs。分段、停頓、時間軸在 speech/common/。
用法：python make_audio.py <set_dir> <out_dir> [--pause 20] [--check 30] [--scenario 文字] [--no-asr]
逐句換（#291）：python make_audio.py <set_dir> <out_dir> --retake <片段編號> | --pick <片段編號> <第幾版> | --compose  [--allow-resynth]
試聽（#327）：python make_audio.py <set_dir> <out_dir> --audition '{"voice": {...}, "parts": [["say", "…"], ["spell", ["K", "I", "M"]]]}'

作法分兩趟：第一趟照時間軸列出要念的每一段；接著照模型分批合成（一次只載入一個模型），
每段念完用 Whisper 聽，不合格就換亂數種子重念；第二趟用合成好的音訊排出整份錄音。
一句一片（#291）：每一句是一片（拼字前、拼字、拼字後各自一片），有固定編號（t4-1、t4-2…；旁白 intro-1），
每片的版本記在 out_dir/takes.json（見 docs/291-…/designs/design.md）。
錄音放哪（#330，見 docs/330-…/designs/design-slice-per-set.md）：對話、演講、拼字的每一版都在題組資料夾 out_dir/takes/<片段編號>/<n>.npy
（#330 之前手動重錄的是 <n>.wav），不跨題組共用；只有旁白（播報員念的固定句子）共用，放 announce_cache/<key>.npy。
舊的共用池 slice_cache/ 只讀（搬移前的題組還在用），由 python -m src move-slices 搬進題組資料夾後清掉。"""
import argparse, hashlib, json, os, re, sys, time, wave
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from check import best_take  # noqa: E402
from spoken import prep, say_numbers  # noqa: E402
from timeline import SR, block_groups, build, build_monologue, one_group, plan_groups, sentences, silence, split_turn, write  # noqa: E402

ANNOUNCER = {"id": "bm_george", "engine": "kokoro", "accent": "en-GB", "role": "announcer"}
MAX_CHARS = 230            # 舊做法（chunk）：一次念太長容易漏字，照句子切開再併到這個長度；一句一片時只用來標出過長的句子
RETAKE_SEEDS = 3           # Breeze、Higgs 一次錄音最多換幾個種子（和一般錄音一樣）
CHUNK_GAP, SPELL_BEFORE, SPELL_AFTER = 0.18, 0.35, 0.45
ANNOUNCE = HERE / "announce_cache"     # 旁白共用（只有播報員念的句子）
LEGACY = HERE / "slice_cache"          # #330 之前的共用池：只讀，搬移後刪掉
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
    slice = turn = None    # 片段編號（t4-1）、屬於哪一輪（旁白是 None）；不算進 key
    book = None            # 這一片屬於哪套題組的片段紀錄（Takes）；旁白不看它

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


def lay_out(script, groups, a, voices, fetch, progress=False, slicing="chunk", places=None):
    """排出整份錄音。fetch(Segment) 回傳那一段的音訊；Segment.slice 是片段編號。
    slicing："sentence" 一句一片（#291 之後錄的題組）；"chunk" 舊做法，幾句併成 230 字一段（舊題組組完整考卷時用，快取才對得上）。
    places：給一個 list 就填入每一片在這段錄音裡的位置與內容，照播放順序。"""
    turns = iter(script["turns"])
    said, spoken = [], []           # 每一輪、每句旁白念了哪些片：[(segment, 在這一輪裡的起點秒數, 長度秒數)]

    def turn(text, speaker, read_as=None):
        t = next(turns)                 # build 照逐字稿順序一輪一輪排
        assert t["text"] == text, (t["id"], text)
        out, pos, mine, n = [], 0, [], 0

        def put(seg, gap_before=0.0, gap_after=0.0):
            nonlocal pos, n
            n += 1
            seg.slice, seg.turn = f"{t['id']}-{n}", t["id"]
            if gap_before:
                out.append(silence(gap_before))
                pos += len(out[-1])
            audio = fetch(seg)
            mine.append((seg, pos / SR, len(audio) / SR))
            out.append(audio)
            pos += len(audio)
            out.append(silence(gap_after))
            pos += len(out[-1])
        for kind, val in split_turn(text):
            if kind == "spell":
                put(Segment(voices[speaker], "spell", val), SPELL_BEFORE, SPELL_AFTER)
            else:
                for c in (sentences(val) if slicing == "sentence" else chunks(val)):
                    put(Segment(voices[speaker], "say", c, read_as), 0, CHUNK_GAP)
        said.append(mine)
        return np.concatenate(out[:-1] if len(out) > 1 else out)

    def announce(t):
        seg = Segment(voices["announcer"], "say", t)
        seg.turn = None
        audio = fetch(seg)
        spoken.append([(seg, 0.0, len(audio) / SR)])
        return audio
    if getattr(a, "section", 1) != 1:
        audio, events = build_monologue(script, groups, a.section, a.scenario, a.pause, a.check, announce, turn, progress=progress)
    else:
        audio, events = build(script, groups, a.scenario, a.pause, a.check, announce, turn, progress=progress, first_question=getattr(a, "first_question", 1))
    if places is not None:
        places += placed(events, said, spoken)
    return audio, events


def placed(events, said, spoken):
    """每一片在整段錄音的起訖秒數：一輪、一句旁白的起點（時間軸）加上片在裡面的位置。"""
    said, spoken, out = iter(said), iter(spoken), []
    for e in events:
        if e["type"] not in ("turn", "announce"):
            continue
        for seg, at, sec in next(said if e["type"] == "turn" else spoken):
            if seg.slice is None:
                seg.slice = f"{e['id']}-1"          # 旁白一句一片，編號照時間軸的 id（intro-1、now1-1）
            start = round(e["start"] + at, 2)
            out.append({"id": seg.slice, "turn": seg.turn, "kind": "announce" if seg.turn is None else ("spell" if seg.kind == "spell" else "say"),
                        "speaker": e.get("speaker", "announcer"), "voice": seg.voice["id"], "engine": seg.voice["engine"],
                        "text": seg.text if seg.kind == "spell" else seg.want, "key": seg.key, "start": start, "end": round(start + sec, 2), "segment": seg})
    return out


def take_one(eng, name, s, hear, start=0):
    """念一片：Breeze、Higgs 沒念對就換種子重念，最多 RETAKE_SEEDS 次；Kokoro 每次念的都一樣，念一次。
    start：從第幾號種子開始（重錄第 n 版用新的一組）。回傳 (音訊, 檢查紀錄)。"""
    seeds = 1 if (name == "kokoro" or hear is None) else RETAKE_SEEDS

    def make(seed):
        a = trim(eng.say(s.text, s.voice, seed))
        return a, len(a) / SR
    take = best_take(make, hear, s.kind, s.want, seeds, pace=name != "kokoro", start=start) if hear else \
        {"audio": make(start)[0], "heard": "", "score": 0.0, "why": "沒檢查", "seed": start, "tries": 1, "ok": True}
    audio = level(take["audio"])
    info = {"key": s.key, "engine": name, "voice": s.voice["id"], "kind": s.kind, "text": s.text, "seed": take["seed"], "heard": take["heard"],
            "score": round(take["score"], 2), "why": take["why"], "tries": take["tries"], "ok": take["ok"], "seconds": round(len(audio) / SR, 2)}
    return audio, info


def shared(s):
    """旁白（播報員念的句子）才共用；對話、演講、拼字屬於題組自己。"""
    return s.turn is None


def stored(s):
    """這一段已經有的錄音：(音訊, 檢查紀錄) 或 None。旁白看共用的 announce_cache；其他看它題組的片段紀錄。
    兩邊都沒有時看舊的共用池 slice_cache（#330 搬移前的題組；搬完刪掉就不會再命中）。"""
    if not shared(s) and s.book is not None:
        hit = s.book.find(s.key)
        if hit is not None:
            return hit
    for pool in ((ANNOUNCE, LEGACY) if shared(s) else (LEGACY,)):
        f = pool / f"{s.key}.npy"
        if f.exists():
            info = json.loads(f.with_suffix(".json").read_text()) if f.with_suffix(".json").exists() else {}
            return np.load(f), info
    return None


def synthesize(segments, hear, engines, log):
    """照模型分批合成。回傳 {key: 音訊}。hear 為 None 時不檢查、不重念。
    已經有錄音的（stored）不念。新念的旁白存進 announce_cache；對話等題組自己的片段由 Takes.update 存進題組資料夾。"""
    got = {}
    todo = {}
    for s in segments:
        hit = stored(s)
        if hit is not None:
            got[s.key] = hit[0]
            log.append(dict(hit[1], key=s.key, cached=True))
        else:
            todo.setdefault(s.voice["engine"], {})[s.key] = s
    for name in [e for e in engines if e in todo]:
        print(f"載入 {name} 模型，要念 {len(todo[name])} 段…", flush=True)
        eng = ENGINE_CLASSES[name]()
        try:
            for i, s in enumerate(todo[name].values(), 1):
                t0 = time.time()
                audio, info = take_one(eng, name, s, hear)
                if shared(s):
                    ANNOUNCE.mkdir(parents=True, exist_ok=True)
                    np.save(ANNOUNCE / f"{s.key}.npy", audio)
                    (ANNOUNCE / f"{s.key}.json").write_text(json.dumps(info, ensure_ascii=False))
                got[s.key] = audio
                log.append(info)
                print(f"  {name} {i}/{len(todo[name])} {'OK' if info['ok'] else '沒過'} 念了 {info['tries']} 次 {time.time() - t0:.0f}s | {s.text[:50]}", flush=True)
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


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_wav(path):
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32767


class Stop(Exception):
    """指令用錯或做不到（片段不存在、旁白不能重錄、缺快取…）：說明原因，什麼都不改。"""


def load_audio(path):
    path = Path(path)
    return np.load(path) if path.suffix == ".npy" else load_wav(path)


class Takes:
    """一套題組的片段紀錄 out_dir/takes.json：每片有哪些版本、選哪一版、每版的種子與錄音檢查結果。
    每一版的音訊在 out_dir/takes/<片段編號>/<n>.npy（#330；之前手動重錄的是 <n>.wav），記在那一版的 file。
    旁白不存在題組裡（共用 announce_cache）。#330 搬移前的版本 file 是空的（或第 1 版是重錄時複製的 1.wav），音訊在舊共用池 slice_cache。"""
    def __init__(self, folder):
        self.dir = Path(folder)
        f = self.dir / "takes.json"
        self.data = json.loads(f.read_text()) if f.exists() else None
        self.warned = set()

    @property
    def slices(self):
        return {x["id"]: x for x in (self.data or {}).get("slices", [])}

    @staticmethod
    def chosen(sl):
        return next((t for t in sl["takes"] if t["n"] == sl["selected"]), None)

    def audio_of(self, take):
        """這一版的音訊；檔案不見了回傳 None。
        題組資料夾的 .npy 最優先；搬移前的版本（沒有 file，或第 1 版只有重錄時複製的 1.wav）看舊共用池，和以前一模一樣；最後才用 wav。"""
        f = self.dir / take["file"] if take.get("file") else None
        if f is not None and f.suffix == ".npy" and f.exists():
            return np.load(f)
        legacy = LEGACY / f"{take['key']}.npy"
        if (f is None or take["n"] == 1) and legacy.exists():
            return np.load(legacy)
        if f is not None and f.exists():
            return load_audio(f)
        return None

    def find(self, key):
        """這套題組裡念過這段話（同一個 key）的錄音：(音訊, 檢查紀錄) 或 None。旁白不算（共用）。
        同一句話換了片段編號（逐字稿前面多一句、少一句）也找得到，不用重念。"""
        for sl in (self.data or {}).get("slices", []):
            if sl.get("kind") == "announce":
                continue
            for t in sorted(sl["takes"], key=lambda t: t["n"] != sl.get("selected")):
                if t["key"] == key and (audio := self.audio_of(t)) is not None:
                    info = {"engine": t.get("engine"), "voice": sl.get("voice"), "kind": sl.get("kind"), "text": sl.get("text"),
                            **{k: t.get(k) for k in ("seed", "heard", "score", "why", "tries", "ok", "seconds")}}
                    return audio, info
        return None

    def reusable(self, sl, key):
        """這一片裡已經有、同一個 key（同一個聲音念同一句）、錄音檔還在的版本；沒有是 None（#327 換回原本的聲音）。
        優先選離開那個 key 時選定的那一版（片段的 picked），沒記到就選最新的一版。"""
        hits = [t for t in sl["takes"] if t["key"] == key]
        want = (sl.get("picked") or {}).get(key)
        for t in sorted(hits, key=lambda t: (t["n"] != want, -t["n"])):
            if self.audio_of(t) is not None:
                return t
        return None

    def has(self, seg):
        """組得起來嗎：旁白看共用池，其他看這套題組（或舊共用池）。"""
        return stored(seg) is not None

    def override(self, seg):
        """選定的版本文字和聲音沒變（Segment.key 一樣）→ 回傳那一版的音訊；交給一般的 fetch 就回傳 None。
        旁白不看選定的版本（共用池）。音訊不見了回傳 None，照缺錄音的規則處理。"""
        sl = self.slices.get(seg.slice)
        take = sl and self.chosen(sl)
        if not take or shared(seg):
            return None
        if take["key"] != seg.key:
            back = self.reusable(sl, seg.key)
            if back is not None:                    # 換回原本的聲音（或文字改回來）：用這一片當時的版本，不重念（#327）
                return self.audio_of(back)
            if take["n"] != 1 and seg.slice not in self.warned:
                self.warned.add(seg.slice)
                print(f"警告：{seg.slice} 的文字或聲音變了，不用選定的第 {take['n']} 版（那是「{sl['text'][:40]}」錄的）", flush=True)
            return None
        audio = self.audio_of(take)
        if audio is None and take["n"] != 1 and seg.slice not in self.warned:
            self.warned.add(seg.slice)
            print(f"警告：{seg.slice} 選定的第 {take['n']} 版錄音檔不見了（{take.get('file')}），改用這套題組裡同一句的其他版本", flush=True)
        return audio

    def fetch(self, fetch):
        """包住 fetch：選定的版本拿得到就用它，其他照原本的 fetch（片段標上屬於這套題組）。"""
        def get(seg):
            seg.book = self
            a = self.override(seg)
            return a if a is not None else fetch(seg)
        return get

    def save(self, slice_id, n, audio):
        """把一版存進題組資料夾，回傳記在 file 的相對路徑。"""
        rel = f"takes/{slice_id}/{n}.npy"
        (self.dir / rel).parent.mkdir(parents=True, exist_ok=True)
        np.save(self.dir / rel, audio)
        return rel

    def update(self, places, infos, layout, set_id, got=None):
        """組合完：照這次的片段重寫紀錄。版本一律保留；文字或聲音變了的片段多一版並選它，音訊存進題組資料夾。
        選定的版本還在舊共用池（#330 搬移前）的，順便複製一份進題組資料夾（位元組一模一樣）。
        這次沒出現的舊片段（句數變了）留著、標 gone，不刪。got：這次念的、從別處拿到的音訊 {key: 音訊}。"""
        got = got or {}
        old, out, seen = self.slices, [], set()
        for p in places:
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            sl = dict(old.get(p["id"]) or {"takes": []})
            sl.pop("gone", None)
            sl.update({k: v for k, v in p.items() if k != "segment"}, long=len(p["text"]) > MAX_CHARS if p["kind"] != "spell" else False)
            take = self.chosen(sl) if sl.get("selected") else None
            if not take or take["key"] != p["key"]:
                if take:                            # 記下離開這個聲音（或文字）時選的是哪一版，換回來時選回它（#327）
                    sl["picked"] = {**(sl.get("picked") or {}), take["key"]: take["n"]}
                take = self.reusable(sl, p["key"])
                if take is None:
                    info = infos.get(p["key"], {})
                    take = {"n": len(sl["takes"]) + 1, "key": p["key"], "file": None, "at": info.get("at") or now(), "voice": p["voice"],
                            **{k: info.get(k) for k in ("engine", "seed", "heard", "score", "why", "tries", "ok", "seconds")}}
                    take["engine"] = take["engine"] or p["engine"]
                    sl["takes"] = sl["takes"] + [take]
                sl["selected"] = take["n"]
            if p["kind"] != "announce":
                src, f = LEGACY / f"{take['key']}.npy", take.get("file")
                if f is None:
                    audio = np.load(src) if src.exists() else got.get(p["key"])
                else:
                    audio = np.load(src) if take["n"] == 1 and f.endswith(".wav") and src.exists() else None
                if audio is not None:
                    take = dict(take, file=self.save(p["id"], take["n"], audio))
                    sl["takes"] = [take if t["n"] == take["n"] else t for t in sl["takes"]]
            out.append(sl)
        out += [dict(x, gone=True) for i, x in old.items() if i not in seen]
        self.data = {"version": 1, "set_id": set_id, "slicing": "sentence", "layout": layout, "slices": out}
        (self.dir / "takes.json").write_text(json.dumps(self.data, ensure_ascii=False, indent=1))


def layout_of(a):
    return {k: getattr(a, k) for k in ("pause", "check", "scenario", "section", "first_question")}


def compose(set_dir, out_dir, a, book, hear, engines, allow_resynth=True, keep=()):
    """照片段紀錄組出整段錄音：選了重錄版本的片段用那一版，其他用快取；快取沒有的要念（allow_resynth），否則停下說明。
    keep：已經準備好、不算缺的片段編號（重錄的那一片）。寫出 full.mp3、timing.json、speech_check.json、takes.json。"""
    script, voices, groups = load_set(set_dir, a.section, a.first_question)
    segs, need = {}, []

    def collect(s):
        segs.setdefault(s.key, s)
        if s.slice not in keep and not book.has(s):
            need.append(s.slice or s.text[:30])
        return silence(0.01)
    lay_out(script, groups, a, voices, book.fetch(collect), slicing="sentence")
    if need and not allow_resynth:
        raise Stop(f"這些片段沒有快取、也沒有選定的版本，要重念才組得起來：{'、'.join(need[:12])}{' …' if len(need) > 12 else ''}\n"
                   "（多半是在別的工作目錄錄的，或錄音檔被刪了；確定要重念加 --allow-resynth）")
    log = []
    got = synthesize(list(segs.values()), hear, engines, log)
    infos = {x["key"]: x for x in log}
    places = []
    os.makedirs(out_dir, exist_ok=True)
    audio, events = lay_out(script, groups, a, voices, book.fetch(lambda s: got[s.key]), progress=True, slicing="sentence", places=places)
    write(out_dir, script["set_id"], audio, events)
    book.update(places, infos, layout_of(a), script["set_id"], got)
    for p in places:
        if p["kind"] != "spell" and len(p["text"]) > MAX_CHARS:
            print(f"警告：{p['id']} 一句超過 {MAX_CHARS} 字，照樣整句念（漏字的機會比較高）：{p['text'][:60]}…")
    picked = [dict(Takes.chosen(sl), slice=sl["id"], text=sl["text"]) for sl in book.data["slices"] if not sl.get("gone")]
    bad = [x for x in picked if x.get("ok") is False]
    json.dump({"set_id": script["set_id"], "segments": len(log), "not_ok": len(bad), "retried": sum(1 for x in log if (x.get("tries") or 1) > 1),
               "log": log, "selected": picked}, open(f"{out_dir}/speech_check.json", "w"), indent=1, ensure_ascii=False)
    for x in bad:
        print(f"  沒過：{x['slice']} 第 {x['n']} 版 {x.get('why')} | {x['text'][:60]} -> {(x.get('heard') or '')[:60]}")
    print(f"ASR flagged segments: {len(bad)} / {len(picked)}")
    return book


def book_for(out_dir, a):
    """逐句換要先有片段紀錄；排法（停頓秒數、播報）沿用錄音當時記下的，組出來的時間軸才一樣。"""
    book = Takes(out_dir)
    if book.data is None:
        raise Stop("這套題組沒有片段紀錄（audio/takes.json）：是一句一片之前錄的舊題組，第一版不支援逐句換；要改就整套重出")
    for k, v in book.data["layout"].items():
        setattr(a, k, v)
    return book


def current(set_dir, a, book, slice_id):
    """這一片現在的樣子（照目前的逐字稿與聲音排一次，不念）。"""
    script, voices, groups = load_set(set_dir, a.section, a.first_question)
    places = []
    lay_out(script, groups, a, voices, lambda s: silence(0.01), slicing="sentence", places=places)
    p = next((x for x in places if x["id"] == slice_id), None)
    if not p:
        raise Stop(f"沒有這一片：{slice_id}（用 slices 指令看片段編號）")
    return p


def retake(set_dir, out_dir, a, slice_id, hear, engines, allow_resynth=False):
    """重錄一片：多一個新版本（換一組種子）並選它，其他片不重念，再組回整段。"""
    book = book_for(out_dir, a)
    p = current(set_dir, a, book, slice_id)
    if p["kind"] == "announce":
        raise Stop(f"{slice_id} 是旁白（Kokoro 播報），第一版不支援重錄")
    if p["engine"] == "kokoro":
        raise Stop(f"{slice_id} 是 Kokoro 的聲音（{p['voice']}），Kokoro 每次念的都一樣，重錄不會不同，第一版不支援")
    sl = book.slices.get(slice_id)
    if not sl or sl.get("gone"):
        raise Stop(f"片段紀錄裡還沒有 {slice_id}（逐字稿改過、還沒重錄）：先跑 run <題組> --from speak --force（只會念改到的句子）")
    n = len(sl["takes"]) + 1
    seg = p["segment"]
    # 先確認其他片組得起來，再花時間念
    keep = {slice_id}
    script, voices, groups = load_set(set_dir, a.section, a.first_question)
    missing = []

    def probe(s):
        if s.slice not in keep and not book.has(s):
            missing.append(s.slice)
        return silence(0.01)
    lay_out(script, groups, a, voices, book.fetch(probe), slicing="sentence")
    if missing and not allow_resynth:
        raise Stop(f"這些片段沒有快取、也沒有選定的版本，要重念才組得起來：{'、'.join(missing[:12])}\n（確定要重念加 --allow-resynth）")
    print(f"重錄 {slice_id} 第 {n} 版（{p['engine']} {p['voice']}）：{p['text'][:60]}", flush=True)
    eng = ENGINE_CLASSES[p["engine"]]()
    try:
        audio, info = take_one(eng, p["engine"], seg, hear, start=(n - 1) * RETAKE_SEEDS)
    finally:
        eng.close()
    takes = []
    for t in sl["takes"]:
        if not t.get("file") and (old := book.audio_of(t)) is not None:          # 搬移前的舊版：也存一份到題組資料夾
            t = dict(t, file=book.save(slice_id, t["n"], old))
        takes.append(t)
    takes.append({"n": n, "file": book.save(slice_id, n, audio), "at": now(), "voice": p["voice"], **{k: info[k] for k in ("key", "engine", "seed", "heard", "score", "why", "tries", "ok", "seconds")}})
    book.data["slices"] = [dict(x, takes=takes, selected=n) if x["id"] == slice_id else x for x in book.data["slices"]]
    print(f"{slice_id} 第 {n} 版：{'通過' if info['ok'] else '檢查沒過（用分數最好的一次）'}，種子 {info['seed']}，念了 {info['tries']} 次" + (f"，{info['why']}" if info["why"] else ""))
    return compose(set_dir, out_dir, a, book, hear, engines, allow_resynth, keep=keep)


def pick(set_dir, out_dir, a, slice_id, n, hear, engines, allow_resynth=False):
    """選定某一版（其他版不刪），再組回整段。"""
    book = book_for(out_dir, a)
    p = current(set_dir, a, book, slice_id)
    sl = book.slices.get(slice_id)
    take = next((t for t in (sl or {}).get("takes", []) if t["n"] == n), None)
    if not take:
        raise Stop(f"{slice_id} 沒有第 {n} 版（有 {'、'.join(str(t['n']) for t in (sl or {}).get('takes', [])) or '0'} 版）")
    if take["key"] != p["key"]:
        raise Stop(f"{slice_id} 第 {n} 版是文字或聲音改之前錄的，不能選")
    if book.audio_of(take) is None:
        raise Stop(f"{slice_id} 第 {n} 版的錄音檔不見了（{take.get('file') or 'takes/' + slice_id + '/' + str(n) + '.npy'}）")
    book.data["slices"] = [dict(x, selected=n) if x["id"] == slice_id else x for x in book.data["slices"]]
    return compose(set_dir, out_dir, a, book, hear, engines, allow_resynth)       # 選的那一版上面確認過拿得到，其他片照缺快取的規則


def audition(out_dir, req):
    """試聽（#327）：用 req["voice"] 念 req["parts"]（[["say", 文字] | ["spell", [字母…]]]），不檢查、不進片段紀錄。
    寫 out_dir/<聲音>.npy 和 <聲音>.json（念了什麼）。換聲音前先聽聽看用，正式錄音照常檢查。"""
    voice = dict(req["voice"], engine=req["voice"].get("engine", "kokoro"))
    segs = [Segment(voice, kind, val) for kind, val in req["parts"]]
    eng = ENGINE_CLASSES[voice["engine"]]()
    try:
        pieces = [take_one(eng, voice["engine"], s, None)[0] for s in segs]
    finally:
        eng.close()
    audio = np.concatenate([x for p in pieces for x in (p, silence(SPELL_BEFORE))][:-1])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / f"{voice['id']}.npy", audio)
    (out / f"{voice['id']}.json").write_text(json.dumps({"voice": voice["id"], "engine": voice["engine"], "parts": req["parts"],
                                                         "seconds": round(len(audio) / SR, 2), "at": now()}, ensure_ascii=False))
    print(f"試聽好了：{voice['id']}（{voice['engine']}）{len(audio) / SR:.1f} 秒", flush=True)


def main(argv=None):
    sys.path.insert(0, str(HERE))
    import engines as E
    for k, v in E.ENGINES.items():
        ENGINE_CLASSES.setdefault(k, v)          # 測試會先放假的模型
    ap = argparse.ArgumentParser(); ap.add_argument("set_dir"); ap.add_argument("out_dir")
    ap.add_argument("--pause", type=float, default=20); ap.add_argument("--check", type=float, default=30)
    ap.add_argument("--scenario", default=DEFAULT_SCENARIO)
    ap.add_argument("--no-asr", action="store_true", help="不檢查、不重念（只用來快速試跑）")
    ap.add_argument("--section", type=int, default=1, help="雅思聽力的 section；不是 1 時整場不中斷（一人獨白）")
    ap.add_argument("--first-question", type=int, default=1, help="播報的題號從幾號開始（只有 section 不是 1 時用）")
    ap.add_argument("--retake", metavar="片段編號", help="重錄一片，多一個新版本並選它，再組回整段")
    ap.add_argument("--pick", nargs=2, metavar=("片段編號", "第幾版"), help="選定某一版，再組回整段")
    ap.add_argument("--compose", action="store_true", help="照片段紀錄重新組合，不念新的")
    ap.add_argument("--allow-resynth", action="store_true", help="逐句換時，缺快取的片段照樣重念（預設停下說明）")
    ap.add_argument("--audition", metavar="JSON", help='試聽（#327）：{"voice": 聲音, "parts": [["say", 文字], ["spell", [字母…]]]}，寫 out_dir/<聲音>.npy')
    a = ap.parse_args(argv)
    if a.audition:
        audition(a.out_dir, json.loads(a.audition))          # 只是試聽：不檢查、不載入 Whisper
        return
    needs_ear = not a.no_asr and not ((a.pick or a.compose) and not a.allow_resynth)       # 選版、重組不念新的，不用載入 Whisper
    hear = whisper() if needs_ear else None
    try:
        if a.retake:
            retake(a.set_dir, a.out_dir, a, a.retake, hear, E.ORDER, a.allow_resynth)
        elif a.pick:
            pick(a.set_dir, a.out_dir, a, a.pick[0], int(a.pick[1]), hear, E.ORDER, a.allow_resynth)
        elif a.compose:
            compose(a.set_dir, a.out_dir, a, book_for(a.out_dir, a), hear, E.ORDER, a.allow_resynth)
        else:
            compose(a.set_dir, a.out_dir, a, Takes(a.out_dir), hear, E.ORDER)       # 一般錄音：一句一片，缺的就念
    except Stop as e:
        print(e, flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
