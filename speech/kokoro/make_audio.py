"""Kokoro：script.json -> full.mp3 + timing.json。分段、停頓、時間軸在 speech/common/。
用法：python make_audio.py <set_dir> <out_dir> [--pause 20] [--check 30] [--no-asr] [--scenario 文字]"""
import sys, re, json, hashlib, os, argparse
from pathlib import Path
import numpy as np
from kokoro_onnx import Kokoro

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from spoken import apply_read_as, letter_text, prep  # noqa: E402
from timeline import SPELL_RE, SR, build, plan_groups, silence, write  # noqa: E402

VOICES = {"announcer": ("bm_george", "en-gb"), "A": ("am_michael", "en-us"), "B": ("bf_emma", "en-gb")}   # 舊題組沒有選角時用這組
SPEEDS = {}

def use_cast(cast):
    """照題組的選角換掉聲音。"""
    for role in ("A", "B"):
        VOICES[role] = (cast[role]["id"], cast[role]["accent"].lower())
        if cast[role].get("speed"): SPEEDS[role] = cast[role]["speed"]

class Voice:
    def __init__(self, cache_dir):
        self.k = Kokoro("models/kokoro-v1.0.onnx", "models/voices-v1.0.bin")
        self.cache = cache_dir; os.makedirs(cache_dir, exist_ok=True)
    def say(self, text, role, speed=None):
        voice, lang = VOICES[role]
        t = prep(text)
        speed = speed or SPEEDS.get(role) or (0.95 if role != "announcer" else 0.92)
        key = hashlib.sha1(f"{voice}|{lang}|{t}|{speed}".encode()).hexdigest()[:16]
        f = f"{self.cache}/{key}.npy"
        if os.path.exists(f): return np.load(f)
        s, sr = self.k.create(t, voice=voice, speed=speed, lang=lang)
        assert sr == SR
        np.save(f, s.astype(np.float32)); return s.astype(np.float32)

SPELL_PAUSE = 0.6
LETTER_GAP = 0.6   # 字母之間的靜音秒數

def trim(s):
    """切掉字母音檔前後的靜音，字母之間的停頓才會一樣長。"""
    loud = np.flatnonzero(np.abs(s) > 0.02 * np.abs(s).max())
    return s[max(loud[0] - 240, 0): loud[-1] + 1200] if len(loud) else s

def spell(V, word, role):
    """一個字母合成一次，字母才不會黏在一起。"""
    out = []
    for c in word.split("-"): out += [trim(V.say(letter_text(c), role, speed=0.8)), silence(LETTER_GAP)]
    return np.concatenate(out[:-1])

def say_turn(V, text, role, read_as=None):
    """拼字前後切開：名字念完停 SPELL_PAUSE 秒再拼，拼完也停一下再接後面的話。read_as：稿子寫明的號碼念法（#310）。"""
    text = apply_read_as(text, read_as)
    out, last = [], 0
    for m in SPELL_RE.finditer(text):
        pre = text[last:m.start()].strip()
        if pre: out += [V.say(pre, role), silence(SPELL_PAUSE)]
        out += [spell(V, m.group(0), role), silence(0.4)]
        last = m.end()
    rest = text[last:].lstrip(" .,")
    if rest or not out: out.append(V.say(rest or text, role))
    return np.concatenate(out)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("set_dir"); ap.add_argument("out_dir")
    ap.add_argument("--pause", type=float, default=20); ap.add_argument("--check", type=float, default=30)
    ap.add_argument("--no-asr", action="store_true")
    ap.add_argument("--scenario", default="You will hear a conversation.")
    a = ap.parse_args()
    script = json.load(open(f"{a.set_dir}/script.json"))
    skeleton = json.load(open(f"{a.set_dir}/skeleton.json"))
    if skeleton.get("cast"): use_cast(skeleton["cast"])
    groups = plan_groups(f"{a.set_dir}/paper.json", script)
    for g in groups: print("group q%d-%d [%s] break after %s" % (g["first"], g["last"], g["section"], g["break_after"]))
    print("載入 Kokoro 模型…", flush=True)
    V = Voice("slice_cache"); os.makedirs(a.out_dir, exist_ok=True)
    audio, events = build(script, groups, a.scenario, a.pause, a.check, lambda t: V.say(t, "announcer"), lambda t, sp, ra=None: say_turn(V, t, sp, ra))
    write(a.out_dir, script["set_id"], audio, events)
    if not a.no_asr:
        from asr import transcribe
        norm = lambda s: re.findall(r"[a-z']+", s.lower())
        bad = 0
        for e in events:
            if e["type"] != "turn": continue
            i0, i1 = int(e["start"] * SR), int(e["end"] * SR)
            heard = set(norm(transcribe(audio[i0:i1], SR))); want = norm(prep(e["text"]))
            miss = sum(w not in heard for w in want) / len(want)
            if miss > 0.2: bad += 1; print("  check", e["id"], f"{miss:.0%} words not heard")
        print("ASR flagged turns:", bad)
if __name__ == "__main__":
    main()
