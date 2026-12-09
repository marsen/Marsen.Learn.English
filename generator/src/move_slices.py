"""move-slices（#330）：把錄音片段從共用池 speech/mixed/slice_cache 搬進各自的題組資料夾，旁白搬進共用的 announce_cache，驗證錄音不變，再清掉舊池子。
設計見 docs/330-…/designs/design-slice-per-set.md。

  move-slices --dry-run            只列出：要複製幾片、多大、哪些片段找不到、舊池子有多少沒人用；不改任何檔
  move-slices                      複製＋改 takes.json＋驗證（舊池子不動）
  move-slices --clean [--dry-run]  上面全做，驗證全過才刪掉舊池子 speech/mixed/slice_cache；--dry-run 只列出會刪多少

做法：
- 題組（results/sets/*，有 audio/takes.json 的）每一片的每一版：
  對話、演講、拼字 → 複製到 audio/takes/<片段編號>/<n>.npy，takes.json 那一版的 file 記這個路徑（複製完比對 sha256，位元組一模一樣）。
  搬哪幾版照錄音程式原本的找法（make_audio.py 的 Takes.audio_of）：沒有 file 的版本，和第 1 版（重錄時另存的 1.wav 是轉成 16 bit 的副本，
  組錄音一直用的是池子裡的 npy）。手動重錄的第 2 版以後本來就在題組資料夾（wav），不動。
  旁白 → 複製到 speech/mixed/announce_cache/<key>.npy（＋檢查紀錄 .json），takes.json 不變。
- 完整考卷（results/exams/*）裡題號變了的播報句、全卷最後一句不屬於任何題組：照 audio/speech_check.json 的 key 一起複製到 announce_cache。
- 只複製，不刪舊檔；takes.json 保留原本的修改時間（錄音沒變）。跑第二次只補還沒搬的。
- 驗證（每次不加 --dry-run 都做）：每套題組、每份完整考卷照「舊找法（只看舊池子）」和「新找法（只看題組資料夾＋announce_cache，不看舊池子）」
  各排一次整段錄音，兩邊的 PCM 雜湊要一樣；再用新找法的 PCM 照錄音時同樣的參數轉 mp3，和現在的 full.mp3 比雜湊。
  mp3 對不上、但兩種找法一樣的，是成品本來就比片段舊（例如題組重錄後考卷還沒重組），和搬移無關，另外列出。
- --clean：驗證全過（兩種找法都一樣、沒有缺檔）才刪舊池子。沒有片段紀錄的舊題組（一句一片之前錄的）用的片段也一起刪，列出是哪幾套。
"""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from .core.jsonio import read_json
from .errors import StepError
from .paths import exams_dir, sets_dir
from .providers.speech.mixed import MIXED_DIR
from .steps.base import Step

USAGE = "用法：move-slices [--dry-run] [--clean]"
_SPEECH = {}


def speech():
    """載入錄音程式（speech/mixed/make_audio.py、make_exam.py、engines.py）。只排版面、不載入模型。"""
    if not _SPEECH:
        common, mixed = str(MIXED_DIR.parent / "common"), str(MIXED_DIR)
        sys.path.insert(0, common)
        sys.path.insert(0, mixed)
        try:
            mods = {}
            for name in ("engines", "make_exam"):
                spec = importlib.util.spec_from_file_location(f"move_slices_{name}", MIXED_DIR / f"{name}.py")
                mods[name] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mods[name])
        finally:
            sys.modules.pop("make_audio", None)           # make_exam 用名字 import make_audio；還回去，別的地方才不會拿錯（同 tests/test_takes.py）
            sys.path.remove(mixed)
        mk = mods["make_exam"].mk
        for k, v in mods["engines"].ENGINES.items():
            mk.ENGINE_CLASSES.setdefault(k, v)            # Segment.key 要算進語速、參考錄音，和錄音時一樣
        _SPEECH.update(mk=mk, me=mods["make_exam"])
    return _SPEECH["mk"], _SPEECH["me"]


def legacy():
    return MIXED_DIR / "slice_cache"


def announce_pool():
    return MIXED_DIR / "announce_cache"


def _sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def _size(files):
    return sum(f.stat().st_size for f in files if f.exists())


def _mb(n):
    return f"{n / 1e6:,.0f} MB" if n < 1e9 else f"{n / 1e9:.2f} GB"


def plan():
    """要搬什麼（不寫檔）。"""
    old, pool = legacy(), announce_pool()
    sets, no_book, copies, announce, missing, referenced = [], [], [], {}, [], set()
    set_keys = set()
    for d in sorted(p for p in sets_dir().iterdir() if p.is_dir()) if sets_dir().is_dir() else []:
        f = d / "audio" / "takes.json"
        if not f.exists():
            no_book.append(d.name)
            continue
        book = read_json(f)
        changes = []
        for sl in book["slices"]:
            for t in sl["takes"]:
                set_keys.add(t["key"])
                src = old / f"{t['key']}.npy"
                if sl.get("kind") == "announce":
                    referenced.add(src)
                    if (pool / src.name).exists():
                        continue
                    if src.exists():
                        announce.setdefault(t["key"], src)
                    else:
                        missing.append(f"{d.name} {sl['id']} 第 {t['n']} 版（旁白）")
                    continue
                file = t.get("file")
                if file and file.endswith(".npy"):
                    if not (d / "audio" / file).exists():
                        missing.append(f"{d.name} {sl['id']} 第 {t['n']} 版（{file} 不見了）")
                    continue
                if file is None or t["n"] == 1:
                    referenced.add(src)
                    if src.exists():
                        changes.append((sl["id"], t["n"], src, d / "audio" / "takes" / sl["id"] / f"{t['n']}.npy"))
                    elif file is None:
                        missing.append(f"{d.name} {sl['id']} 第 {t['n']} 版")
        sets.append({"dir": d, "book": book, "changes": changes})
        copies += [c[2] for c in changes]
    announcer = speech()[0].ANNOUNCER["id"]
    exams, strays = [], []
    for e in sorted(p for p in exams_dir().iterdir() if (p / "exam.json").exists()) if exams_dir().is_dir() else []:
        exams.append(e)
        check = e / "audio" / "speech_check.json"
        for x in (read_json(check).get("log") or []) if check.exists() else []:
            k = x.get("key")
            if not k or k in set_keys:
                continue
            src = old / f"{k}.npy"
            if x.get("voice") == announcer and x.get("kind") != "spell":
                referenced.add(src)
                if (pool / src.name).exists():
                    continue
                if src.exists():
                    announce.setdefault(k, src)
                else:
                    missing.append(f"考卷 {e.name} 旁白 {k}")
            else:
                strays.append(f"考卷 {e.name} {x.get('voice')} {(x.get('text') or '')[:30]}")
    pool_files = sorted(old.glob("*.npy")) if old.is_dir() else []
    unused = [f for f in pool_files if f not in referenced]
    return {"sets": sets, "no_book": no_book, "exams": exams, "copies": copies, "announce": announce, "missing": missing,
            "strays": strays, "pool": pool_files, "unused": unused}


def _write_keep_mtime(f, data):
    """寫到暫存檔再換上去：中途中斷時 takes.json 不會只寫一半。"""
    f = Path(f)
    st = os.stat(f)
    tmp = f.with_name(f.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(tmp, f)


def _copy(src, dst):
    """複製到暫存檔再換上去：中途中斷不會留下只寫一半的檔，重跑才補得上。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        tmp = dst.with_name(dst.name + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    if _sha(src) != _sha(dst):
        raise StepError(f"複製後內容不一樣：{src} → {dst}（{dst} 原本就有、內容不同？什麼都沒刪，先查清楚）", 1)


def apply(p):
    """複製、改 takes.json。回傳複製了幾個檔。"""
    n = 0
    for s in p["sets"]:
        if not s["changes"]:
            continue
        files = {}
        for sid, num, src, dst in s["changes"]:
            _copy(src, dst)
            files[(sid, num)] = f"takes/{sid}/{num}.npy"
            n += 1
        for sl in s["book"]["slices"]:
            sl["takes"] = [dict(t, file=files[(sl["id"], t["n"])]) if (sl["id"], t["n"]) in files else t for t in sl["takes"]]
        _write_keep_mtime(s["dir"] / "audio" / "takes.json", s["book"])
    pool = announce_pool()
    for key, src in p["announce"].items():
        _copy(src, pool / src.name)
        if src.with_suffix(".json").exists() and not (pool / f"{key}.json").exists():
            _copy(src.with_suffix(".json"), pool / f"{key}.json")
        n += 1
    return n


def encode(audio):
    """照錄音時一樣的參數（speech/common/timeline.py 的 write）轉 mp3，回傳位元組。"""
    mk, _ = speech()
    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        mk.write(tmp, "verify", audio, [])
        return (Path(tmp) / "full.mp3").read_bytes()


def _pcm_hash(audio):
    import numpy as np
    return hashlib.sha256((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()).hexdigest()


def _old_fetch(mk, book):
    """#330 之前的找法：選定的版本是第 1 版、或沒有存檔 → 舊池子；其他 → 題組資料夾的 wav。只看舊池子，不看新的位置。"""
    import numpy as np

    def get(seg):
        sl = book.slices.get(seg.slice) if book else None
        take = sl and mk.Takes.chosen(sl)
        f = legacy() / f"{seg.key}.npy"
        if take and take["key"] == seg.key and not mk.shared(seg):
            old = take.get("file") if take.get("file") and not take["file"].endswith(".npy") else None
            if take["n"] != 1 and old and (book.dir / old).exists():
                return mk.load_wav(book.dir / old)
            f = legacy() / f"{take['key']}.npy"
        if not f.exists():
            raise LookupError(seg.slice or seg.text[:30])
        return np.load(f)
    return get


def _new_fetch(mk):
    """#330 的找法，不看舊池子：題組資料夾（Takes.override、Takes.find）＋旁白共用的 announce_cache。"""
    def get(seg):
        hit = mk.stored(seg)
        if hit is None:
            raise LookupError(seg.slice or seg.text[:30])
        return hit[0]
    return get


def _without_legacy(mk, fn):
    saved = mk.LEGACY
    mk.LEGACY = MIXED_DIR / ".move-slices-no-legacy"       # 不存在的資料夾：新找法不能偷看舊池子
    try:
        return fn()
    finally:
        mk.LEGACY = saved


def _compare(name, product, layout, mk, has_old):
    """layout(fetch_for_book) → 音訊。回傳一行結果與是否通過（兩種找法一樣、不缺檔）。"""
    try:
        new = _without_legacy(mk, lambda: layout(lambda book: book.fetch(_new_fetch(mk)) if book else _new_fetch(mk)))
    except LookupError as e:
        return f"  ✗ {name}：新位置缺錄音（{e}）", False
    same = None
    if has_old:
        try:
            same = _pcm_hash(layout(lambda book: _old_fetch(mk, book))) == _pcm_hash(new)
        except LookupError as e:
            same = f"舊池子缺 {e}"
    mp3 = product.exists() and hashlib.sha256(encode(new)).hexdigest() == _sha(product)
    if same is False:
        return f"  ✗ {name}：新位置組出來的和舊池子組出來的不一樣", False
    old_note = "兩種找法 PCM 相同" if same is True else ("舊池子已清掉，只比成品" if same is None else f"（{same}，只比成品）")
    if mp3:
        return f"  ✓ {name}：{old_note}，mp3 和現在的成品一模一樣", True
    return f"  △ {name}：{old_note}；mp3 和現在的成品不同（成品本來就比片段舊，和搬移無關：重組一次就好）", True


def verify(p):
    """回傳 (各行結果, 是否全過)。"""
    mk, me = speech()
    has_old = legacy().is_dir()
    lines, ok = [], True
    for s in p["sets"]:
        d = s["dir"]
        a = SimpleNamespace(**s["book"]["layout"])
        with redirect_stdout(io.StringIO()):
            script, voices, groups = mk.load_set(d, a.section, a.first_question)

        def layout(fetch_for, d=d, a=a, script=script, voices=voices, groups=groups):
            return mk.lay_out(script, groups, a, voices, fetch_for(mk.Takes(d / "audio")), slicing="sentence")[0]
        line, good = _compare(d.name, d / "audio" / "full.mp3", layout, mk, has_old)
        lines.append(line)
        ok &= good
    for e in p["exams"]:
        manifest = read_json(e / "exam.json")
        sections = [dict(x, set_dir=str(sets_dir() / Path(x["set_dir"]).name)) for x in manifest["sections"]]
        if any(not (Path(x["set_dir"]) / "audio" / "takes.json").exists() for x in sections):
            lines.append(f"  ✗ 考卷 {e.name}：有題組沒有片段紀錄（一句一片之前錄的），不能只靠題組資料夾組")
            ok = False
            continue

        def layout(fetch_for, sections=sections, manifest=manifest):
            plans = me.load({"sections": sections})
            return _exam_compose(me, mk, plans, fetch_for, manifest.get("gap_seconds", 2), manifest.get("closing"))
        with redirect_stdout(io.StringIO()):
            line, good = _compare(f"考卷 {e.name}", e / "audio" / "full.mp3", layout, mk, has_old)
        lines.append(line)
        ok &= good
    return lines, ok


def _exam_compose(me, mk, plans, fetch_for, gap, closing):
    """make_exam.compose，但每段用自己題組的找法（fetch_for(book)）。"""
    import numpy as np
    parts = []
    for i, p in enumerate(plans):
        if i:
            parts.append(mk.silence(gap))
        audio, _ = mk.lay_out(p["script"], p["groups"], p["args"], p["voices"], fetch_for(p["book"]), slicing=p["slicing"])
        parts.append(audio)
    if closing:
        parts.append(fetch_for(None)(mk.Segment(mk.ANNOUNCER, "say", closing)))
    return np.concatenate(parts)


def summary(p):
    moved = sum(len(s["changes"]) for s in p["sets"])
    lines = [
        f"題組：{len(p['sets'])} 套有片段紀錄；要搬進題組資料夾 {moved} 片（{_mb(_size(p['copies']))}）",
        f"旁白：要複製進 announce_cache {len(p['announce'])} 句（{_mb(_size(list(p['announce'].values())))}）",
        f"完整考卷：{len(p['exams'])} 份",
        f"舊池子 slice_cache：{len(p['pool'])} 片（{_mb(_size(p['pool']))}），其中沒人用的 {len(p['unused'])} 片（{_mb(_size(p['unused']))}）",
    ]
    if p["no_book"]:
        lines.append(f"沒有片段紀錄的舊題組（一句一片之前錄的，不搬；清掉舊池子後要用就整套重錄）：{len(p['no_book'])} 套：{'、'.join(p['no_book'])}")
    if p["missing"]:
        lines.append(f"找不到錄音的版本（本來就聽不到，不影響現在的錄音成品）：{len(p['missing'])} 個：{'、'.join(p['missing'][:10])}{' …' if len(p['missing']) > 10 else ''}")
    if p["strays"]:
        lines.append(f"考卷用到、但不屬於任何有片段紀錄的題組的講話片段：{len(p['strays'])} 個：{'、'.join(p['strays'][:10])}")
    return lines


def _run(ctx):
    flags = ctx["flags"]
    unknown = [k for k in flags if k not in ("dry-run", "clean")]
    if unknown or ctx["args"]:
        raise StepError(f"不認得的參數：{'、'.join(['--' + k for k in unknown] + list(ctx['args']))}\n{USAGE}", 2)
    dry, clean = "dry-run" in flags, "clean" in flags
    p = plan()
    lines = summary(p)
    if dry:
        if clean:
            lines.append(f"--clean 會在驗證全過後刪掉 {legacy()}（{_mb(_size(p['pool']))}）")
        lines.append("--dry-run：只列出，沒有改任何檔")
        return {"stdout": "\n".join(lines)}
    n = apply(p)
    lines.append(f"已複製 {n} 個檔，改了 {sum(1 for s in p['sets'] if s['changes'])} 套題組的 takes.json（修改時間不變）")
    p = plan()                                    # 搬完重看一次：照新的 takes.json 驗證
    results, ok = verify(p)
    lines += ["驗證（新位置組出來的錄音和原本一樣嗎）：", *results]
    if p["strays"] or any("✗" in r for r in results):
        ok = False
    if not clean:
        if not ok:
            lines.append("驗證沒全過：舊池子留著，先看上面 ✗ 的原因")
        elif legacy().is_dir():
            lines.append("驗證全過，可以加 --clean 刪掉舊池子")
        return {"stdout": "\n".join(lines)}
    if not ok:
        raise StepError("\n".join(lines + ["驗證沒全過，不刪舊池子"]), 1)
    if legacy().is_dir():
        size = _size(p["pool"])
        shutil.rmtree(legacy())
        lines.append(f"已刪掉 {legacy()}（{_mb(size)}）")
    return {"stdout": "\n".join(lines)}


move_slices = Step(name="move-slices", kind="command", needs=[], produces=[], run=_run)
