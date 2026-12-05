"""聽錄音作答（#307）的轉文字：full.mp3 照 timing.json 一輪一輪切開，用和錄音檢查同一個 Whisper（make_audio.whisper）轉回文字。
用法：python listen_asr.py <full.mp3> <timing.json> <out.json>

只轉 type 是 turn 的事件（播報不轉）；每一輪前後各多留 PAD 秒。一輪一輪轉：秒數直接對得上輪次，也避開看題的長靜音（Whisper 在長靜音容易憑空生字）。
輸出 {"audio_sha1", "model", "turns": [{"id", "speaker", "start", "end", "heard", "section"?}]}；完整考卷的 id 帶段落前綴（s1-t12）。"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

PAD = 0.1
MODEL = "mlx-community/whisper-large-v3-mlx"     # 和 make_audio.whisper() 用的同一個


def windows(events, total, pad=PAD):
    """要轉的每一輪：(輪次資料, 從幾秒, 到幾秒)。"""
    out = []
    for e in events:
        if e.get("type") != "turn":
            continue
        info = {k: e[k] for k in ("id", "speaker", "start", "end")}
        if "section" in e:
            info["section"] = e["section"]
        out.append((info, max(0.0, e["start"] - pad), min(total, e["end"] + pad)))
    return out


def transcribe(audio, sr, events, hear, progress=None):
    """audio：整份錄音（一維陣列，sr 取樣）；hear(片段) -> 文字。回傳每一輪的 dict（多一個 heard）。"""
    total = len(audio) / sr
    ws = windows(events, total)
    turns = []
    for i, (info, a, b) in enumerate(ws, 1):
        heard = hear(audio[int(a * sr): int(b * sr)])
        turns.append(dict(info, heard=heard))
        if progress:
            progress(f"  [{i}/{len(ws)}] {info['id']}：{heard[:60]}")
    return turns


def sha1_of(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def decode(mp3, sr):
    """mp3 → 單聲道 float32（sr 取樣），用 ffmpeg。"""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(mp3), "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main():
    if len(sys.argv) != 4:
        sys.exit("用法：python listen_asr.py <full.mp3> <timing.json> <out.json>")
    mp3, timing, out = sys.argv[1:]
    import make_audio as mk
    t0 = time.time()
    audio = decode(mp3, mk.SR)
    events = json.loads(Path(timing).read_text(encoding="utf-8"))["events"]
    print(f"載入 Whisper（{MODEL}），一輪一輪轉文字…", flush=True)
    turns = transcribe(audio, mk.SR, events, mk.whisper(), progress=lambda s: print(s, flush=True))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"audio_sha1": sha1_of(mp3), "model": MODEL, "turns": turns}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"轉好 {len(turns)} 輪，{time.time() - t0:.0f} 秒", flush=True)


if __name__ == "__main__":
    main()
