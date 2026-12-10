"""逐句換（#291）：一句一片的錄音，只重錄有問題的那一片，挑版本，再組回整段。
  slices <題組> [<片段編號>] [--play N]   列出全部片段；給片段編號就列它的所有版本（--play 播第 N 版）。只讀
  retake <題組> <片段編號> [--allow-resynth]   重錄一片：多一個新版本並選它，再組回整段
  pick <題組> <片段編號> <第幾版> [--allow-resynth]   選定某一版（其他版不刪），再組回整段
片段紀錄在 audio/takes.json，每一版在 audio/takes/<片段編號>/<n>.npy（#330；之前重錄的是 .wav），旁白在共用的 speech/mixed/announce_cache；實際的重錄、組合在 speech/mixed/make_audio.py（混用模型的環境）。
retake、pick 組完會重新登記 speak（錄音指紋），聽錄音作答（listen）與打包成品就看得出是舊錄音。設計見 docs/291-…/designs/design.md。"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from .core.jsonio import read_json
from .errors import StepError
from .providers.speech import get_speech_provider
from .providers.speech.mixed import MIXED_DIR
from .steps.base import Step

KIND = {"say": "對話", "spell": "拼字", "announce": "旁白"}


def _book(d):
    f = d / "audio" / "takes.json"
    if not f.exists():
        raise StepError(f"{d.name} 沒有片段紀錄（audio/takes.json）：是一句一片之前錄的舊題組，第一版不支援逐句換；要改就整套重出", 1)
    return read_json(f)


def _chosen(sl):
    return next((t for t in sl["takes"] if t["n"] == sl["selected"]), {})


def take_file(d, take, kind=None):
    """這一版的錄音檔，找法和錄音程式（speech/mixed/make_audio.py 的 Takes.audio_of）一樣：
    題組資料夾的 .npy → 搬移前的版本看舊共用池（沒有 file，或第 1 版只有重錄時複製的 1.wav）→ 題組資料夾的 wav；
    旁白（kind == "announce"）沒有 file，看共用的 announce_cache。檔案不在時回傳最該在的位置。"""
    f = Path(d) / "audio" / take["file"] if take.get("file") else None
    if f is not None and f.suffix == ".npy":
        return f
    announce, legacy = MIXED_DIR / "announce_cache", MIXED_DIR / "slice_cache"     # 旁白共用（#330）；#330 之前的共用池（搬移前的題組）
    pools = (announce, legacy) if kind == "announce" else (legacy,)
    if f is None or take["n"] == 1:
        for pool in pools:
            if (pool / f"{take['key']}.npy").exists():
                return pool / f"{take['key']}.npy"
    return f or pools[0] / f"{take['key']}.npy"


def _check(take):
    if take.get("ok") is None:
        return "沒有檢查紀錄"
    return ("通過" if take["ok"] else "檢查沒過") + (f"（{take['why']}）" if take.get("why") else "") + (f" 分數 {take['score']}" if take.get("score") is not None else "")


def list_slices(book):
    lines = [f"{book['set_id']}：{sum(1 for s in book['slices'] if not s.get('gone'))} 片（照播放順序）"]
    for s in book["slices"]:
        if s.get("gone"):
            continue
        t = _chosen(s)
        flag = "  ⚠檢查沒過" if t.get("ok") is False else ""
        more = f"  共 {len(s['takes'])} 版，選第 {s['selected']} 版" if len(s["takes"]) > 1 else ""
        lines.append(f"  {s['id']:<10} {KIND.get(s['kind'], s['kind'])} {s['speaker']}（{s['voice']}，{s['engine']}） {s['start']:.2f}–{s['end']:.2f}s{more}{flag}  {s['text'][:70]}")
    gone = [s["id"] for s in book["slices"] if s.get("gone")]
    if gone:
        lines.append(f"  逐字稿改過後不見了的舊片段（版本留著）：{'、'.join(gone)}")
    return "\n".join(lines)


def list_takes(d, sl):
    lines = [f"{sl['id']} {KIND.get(sl['kind'], sl['kind'])} {sl['speaker']}（{sl['voice']}，{sl['engine']}）：{sl['text']}"]
    for t in sl["takes"]:
        mark = "＊" if t["n"] == sl["selected"] else " "
        stale = "  （文字或聲音改之前錄的，不能選）" if t["key"] != sl["key"] else ""
        lines.append(f" {mark}第 {t['n']} 版  種子 {t.get('seed')}  {t.get('seconds')}s  {_check(t)}  {t.get('at') or ''}{stale}")
        lines.append(f"      聽到：{t.get('heard') or '—'}")
        lines.append(f"      檔案：{take_file(d, t, sl.get('kind'))}")
    lines.append("＊是選定的版本")
    return "\n".join(lines)


def _play(d, take, kind=None):
    """播放一版：wav 直接播；npy 先轉成暫存的 wav。macOS 的 afplay。"""
    f = take_file(d, take, kind)
    if not f.exists():
        raise StepError(f"檔案不見了：{f}", 1)
    if f.suffix != ".npy":
        subprocess.run(["afplay", str(f)], check=False)
        return
    import wave

    import numpy as np
    tmp = Path(tempfile.mkdtemp())
    try:
        with wave.open(str(tmp / "take.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes((np.clip(np.load(f), -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(["afplay", str(tmp / "take.wav")], check=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)          # 暫存的 wav 播完就刪


def _slices(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if not args:
        raise StepError("用法：slices <題組資料夾> [<片段編號>] [--play 第幾版]", 2)
    d = Path(args[0]).resolve()
    book = _book(d)
    if len(args) < 2:
        return {"stdout": list_slices(book)}
    sl = next((s for s in book["slices"] if s["id"] == args[1]), None)
    if not sl:
        raise StepError(f"沒有這一片：{args[1]}（不給片段編號會列出全部）", 2)
    out = list_takes(d, sl)
    if flags.get("play") is not None:
        n = flags["play"]
        take = next((t for t in sl["takes"] if str(t["n"]) == str(n)), None)
        if not take:
            raise StepError(f"{sl['id']} 沒有第 {n} 版", 2)
        print(out)
        _play(d, take, sl.get("kind"))
        return {}
    return {"stdout": out}


def _compose_with(d, extra, flags):
    provider = get_speech_provider("mixed")
    try:
        provider["synthesize"](set_dir=d, out_dir=d / "audio", extra=(*extra, *(("--allow-resynth",) if flags.get("allow-resynth") else ())))
    except RuntimeError as e:
        raise StepError(str(e), 1)


def _retake(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if len(args) < 2:
        raise StepError("用法：retake <題組資料夾> <片段編號> [--allow-resynth]", 2)
    d = Path(args[0]).resolve()
    _book(d)
    _compose_with(d, ("--retake", args[1]), flags)
    sl = next(s for s in _book(d)["slices"] if s["id"] == args[1])
    return {"dir": d, "stamps": [{"stage": "speak"}], "event": {"slice": args[1], "take": sl["selected"]},
            "stdout": f"{args[1]} 現在用第 {sl['selected']} 版，已重新組合 audio/full.mp3、timing.json；聽錄音作答、打包要重跑\n"
                      f"比較各版：python -m src slices {args[0]} {args[1]} --play <第幾版>"}


def _pick(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if len(args) < 3 or not args[2].isdigit():
        raise StepError("用法：pick <題組資料夾> <片段編號> <第幾版> [--allow-resynth]", 2)
    d = Path(args[0]).resolve()
    _book(d)
    _compose_with(d, ("--pick", args[1], args[2]), flags)
    return {"dir": d, "stamps": [{"stage": "speak"}], "event": {"slice": args[1], "take": int(args[2])},
            "stdout": f"{args[1]} 改用第 {args[2]} 版，已重新組合 audio/full.mp3、timing.json；聽錄音作答、打包要重跑"}


slices = Step(name="slices", kind="command", needs=[], produces=[], run=_slices)
retake = Step(name="retake", kind="command", needs=["audio/takes.json"], produces=["audio/full.mp3", "audio/timing.json", "audio/takes.json"], run=_retake)
pick = Step(name="pick", kind="command", needs=["audio/takes.json"], produces=["audio/full.mp3", "audio/timing.json", "audio/takes.json"], run=_pick)
