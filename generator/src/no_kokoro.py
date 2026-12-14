"""revoice --no-kokoro（#373）：題組裡用 Kokoro 的角色換成同口音、同性別、同年齡的 Breeze／higgs 聲音，只重錄那些角色的片段。

  revoice <題組或完整考卷>… --no-kokoro [--dry-run]

- 換誰、換成誰：core/cast.py 的 swap_out。其他角色的聲音一個字都不動，旁白（播報員）不換。
- 寫 voice.json（錄音優先讀它，skeleton.json 的選角不動），接著照片段紀錄重新組合（make_audio --compose --allow-resynth）：
  聲音沒變的片段用原本選定的版本，不重念；換了聲音的片段多一版並選它，Kokoro 的舊版本留在 audio/takes.json。
  舊版本補記 voice（當時是哪個聲音念的），之後查得到。
- 先替每一套寫好 voice.json，再一套一套錄；錄到一半停了，再跑同一行會接著錄還沒錄完的（換過聲音、片段還是 Kokoro 的）。
- 錄完重新登記錄音（speak）的指紋：聽錄音作答、打包要重跑；在完整考卷裡的要用 exam 重組（最後印出每份的指令）。
- 選聲音時會避開同一份完整考卷其他段用到的聲音（有得選才避開），所以要換的幾套最好同一行一起給（或給考卷編號）。
- 還沒錄音的新題組（沒有 audio/full.mp3、進度沒登記過 speak）：只寫 voice.json、不錄音，之後照常 run 錄音（錄音讀 voice.json；
  voice.json 只算進錄音的指紋，前面的步驟不會變成過期）。已經有整段錄音、沒有片段紀錄的舊題組照舊略過。
- --as-exam：這次給的題組預定組成同一份完整考卷（還沒有 exam.json），彼此也互相避開聲音（含沒換的角色）。
- --dry-run：只列出每套要換的角色 → 新聲音和要重錄的片數，不改任何檔、不載入模型。
"""
import json
import time
from pathlib import Path

from .core.cast import NO_DIALOGUE_ENGINES, _sounds, describe, engine_of, swap_out
from .core.events import log_event
from .core.jsonio import read_json, write_json
from .core.meta import has_meta, load_meta, read_set, save_meta, stamp
from .errors import StepError
from .paths import exams_dir, sets_dir
from .providers.speech import get_speech_provider
from .recheck import targets
from .studio import exam_sections

USAGE = "用法：revoice <題組或完整考卷（資料夾或編號）>… --no-kokoro [--as-exam] [--dry-run]"


def effective_cast(d):
    """錄音實際用的聲音：voice.json（revoice 換過），沒有就是選角。"""
    f = Path(d) / "voice.json"
    if f.exists():
        return read_json(f)
    return (read_json(Path(d) / "skeleton.json") if (Path(d) / "skeleton.json").exists() else {}).get("cast")


def _book(d):
    f = Path(d) / "audio" / "takes.json"
    return read_json(f) if f.exists() else None


def _talk(book):
    """片段紀錄裡講話的片段（不含旁白、逐字稿改過後不見了的）。"""
    return [s for s in book["slices"] if s.get("kind") != "announce" and not s.get("gone")]


def exams_by_set():
    """{題組名稱: [(考卷編號, [這份考卷的各段題組資料夾])]}，照 results/exams 裡的 exam.json。"""
    out = {}
    root = exams_dir()
    if not root.is_dir():
        return out
    for e in sorted(root.iterdir()):
        if not (e / "exam.json").exists():
            continue
        dirs = [sd for _, sd in exam_sections(e)]
        for sd in dirs:
            out.setdefault(sd.name, []).append((e.name, dirs))
    return out


def recorded(d):
    """錄過音嗎：有整段錄音（audio/full.mp3）或進度登記過錄音（meta 的 speak）。
    沒有片段紀錄的題組要分兩種：還沒錄音的新題組（只換聲音，之後照常錄）、一句一片之前錄的舊題組（不能只重錄一個角色，略過）。"""
    d = Path(d)
    if (d / "audio" / "full.mp3").exists():
        return True
    return has_meta(d) and "speak" in (load_meta(d).get("stages") or {})


def plan(dirs, voices, exams=None):
    """每套要做什麼（不寫檔）。回傳 [{"dir", "set", "do", ...}]，do 是：
    "swap"：要換聲音並重錄（cast 新選角、swaps 換了誰、slices 要重錄的片數）；
    "voice"：還沒錄音（新題組）：只寫 voice.json，不錄音，之後照常 run 錄音（cast、swaps，slices 是 0）；
    "record"：聲音已經換好（上次錄到一半），片段還是 Kokoro 的，要接著錄（slices 片數）；
    "skip"：不用做（why 說明）。"""
    exams = exams_by_set() if exams is None else exams
    planned, out = {}, []
    for d in dirs:
        d = Path(d)
        row = {"dir": d, "set": d.name, "exams": [e for e, _ in exams.get(d.name, []) if e]}     # e 是 None：--as-exam 的預定考卷
        cast, book = effective_cast(d), _book(d)
        if not cast:
            out.append(dict(row, do="skip", why="沒有選角"))
            continue
        kokoro = [r for r in ("A", "B") if cast.get(r) and engine_of(cast[r]) in NO_DIALOGUE_ENGINES]
        fresh = book is None and not recorded(d)
        if kokoro and book is None and not fresh:
            out.append(dict(row, do="skip", why="沒有片段紀錄（audio/takes.json），不能只重錄一個角色；要換就 revoice 後整套重錄"))
            continue
        if kokoro:
            avoid = set()
            for _, members in exams.get(d.name, []):
                for other in members:
                    if other.name != d.name:
                        c = planned.get(other.name) or effective_cast(other) or {}
                        avoid |= set().union(*[_sounds(c[r]) for r in ("A", "B") if c.get(r)])
            seed = read_json(d / "skeleton.json")["seed"]
            try:
                new, swaps = swap_out(cast, voices, seed, avoid)
            except ValueError as e:
                raise StepError(f"{d.name}：{e}", 1)
            planned[d.name] = new
            if fresh:
                out.append(dict(row, do="voice", cast=new, swaps=swaps, slices=0))
                continue
            n = sum(1 for s in _talk(book) if s.get("speaker") in swaps)
            out.append(dict(row, do="swap", cast=new, swaps=swaps, slices=n))
            continue
        left = [s for s in _talk(book or {"slices": []}) if s.get("engine") in NO_DIALOGUE_ENGINES]
        if left:
            out.append(dict(row, do="record", slices=len(left)))
        else:
            out.append(dict(row, do="skip", why="沒有 Kokoro 的對話聲音"))
    return out


def format_row(p):
    where = f"；在考卷 {'、'.join(p['exams'])}" if p["exams"] else ""
    if p["do"] == "skip":
        return f"{p['set']}：略過（{p['why']}）"
    if p["do"] == "record":
        return f"{p['set']}：聲音已經換好，接著重錄 {p['slices']} 片{where}"
    swaps = "；".join(f"{r} {old['id']} → {new['id']}（{describe(new)}，{engine_of(new)}）" for r, (old, new) in p["swaps"].items())
    if p["do"] == "voice":
        return f"{p['set']}：{swaps}；還沒錄音：只換聲音，之後照常 run 錄音{where}"
    return f"{p['set']}：{swaps}，重錄 {p['slices']} 片{where}"


def tag_old_takes(d, roles):
    """換聲音之前，要換的角色的舊版本補記 voice（是哪個聲音念的）：版本的 key 和片段一樣，就是片段現在的聲音念的。"""
    f = Path(d) / "audio" / "takes.json"
    book = json.loads(f.read_text(encoding="utf-8"))          # 和錄音程式寫的格式一樣（make_audio.Takes.update）
    for s in _talk(book):
        if s.get("speaker") in roles:
            for t in s["takes"]:
                if t.get("key") == s.get("key") and not t.get("voice"):
                    t["voice"] = s.get("voice")
    f.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")


def record(d, content, event=None):
    """照片段紀錄重新組合，只念聲音換了的片段（其他用選定的版本），再登記錄音的指紋、記一筆事件（event：事件多記的欄位）。
    #327 工作室換一個角色的聲音（role_voice.py）也用這個。"""
    t0 = time.time()
    try:
        get_speech_provider("mixed")["synthesize"](set_dir=d, out_dir=d / "audio", extra=("--compose", "--allow-resynth"))
    except RuntimeError as e:
        raise StepError(f"{d.name} 錄音失敗：{e}\n修好後再跑同一行，會接著錄還沒錄完的", 1)
    if has_meta(d):
        meta, set_ = load_meta(d), read_set(d)
        stamp(meta, set_, "speak")
        save_meta(d, meta, set_)
        log_event(d, "revoice", 0, time.time() - t0, **(event or {"no_kokoro": True}))


def exam_commands(rows, exams):
    """換過的題組用在哪些完整考卷：每份一行 exam 重組指令（沿用原本的考卷編號）。"""
    touched = {p["set"] for p in rows if p["do"] != "skip"}
    seen, lines = set(), []
    for name in sorted(touched):
        for exam_id, members in exams.get(name, []):
            if exam_id is None or exam_id in seen:
                continue
            seen.add(exam_id)
            lines.append(f"  uv run python -m src exam {' '.join(_short(m) for m in members)} --id {exam_id}")
    return lines


def _short(d):
    return f"results/sets/{d.name}" if Path(d).parent == sets_dir() else str(d)


def run(ctx):
    flags = ctx["flags"]
    unknown = [k for k in flags if k not in ("no-kokoro", "dry-run", "as-exam")]
    if unknown:
        raise StepError(f"不認得的參數：{'、'.join('--' + k for k in unknown)}\n{USAGE}", 2)
    args = list(ctx["args"]) + [v for k in ("no-kokoro", "dry-run", "as-exam") if isinstance(v := flags.get(k), str)]   # --旗標 <位置>：parse_args 把位置當成值
    if not args:
        raise StepError(USAGE, 2)
    dry = "dry-run" in flags
    exams, dirs = exams_by_set(), targets(args)
    if "as-exam" in flags:                                 # 還沒組成完整考卷、預定同一份的幾套：當成同一份考卷互相避開聲音
        for d in dirs:
            exams.setdefault(d.name, []).append((None, dirs))
    rows = plan(dirs, ctx["content"]["voices"], exams)
    todo = [p for p in rows if p["do"] != "skip"]
    lines = [format_row(p) for p in rows]
    fresh = [p for p in todo if p["do"] == "voice"]
    lines.append(f"\n{len(todo)} 套要處理（其中 {len(fresh)} 套還沒錄音、只換聲音）、共重錄 {sum(p['slices'] for p in todo)} 片；{len(rows) - len(todo)} 套略過")
    follow = exam_commands(rows, exams)
    if dry:
        lines.append("--dry-run：只列出，沒有改任何檔")
        if follow:
            lines += ["換完要重組的完整考卷：", *follow]
        return {"stdout": "\n".join(lines)}
    for p in todo:                                         # 先全部寫好 voice.json：錄到一半停了，再跑會接著錄
        if p["do"] == "swap":
            tag_old_takes(p["dir"], set(p["swaps"]))
        if p["do"] in ("swap", "voice"):
            write_json(p["dir"] / "voice.json", p["cast"])
        if p["do"] == "voice":
            log_event(p["dir"], "revoice", 0, 0, no_kokoro=True)
    fresh = [p for p in todo if p["do"] == "voice"]
    todo = [p for p in todo if p["do"] != "voice"]
    print("\n".join(lines), flush=True)
    for i, p in enumerate(todo, 1):
        print(f"\n[{i}/{len(todo)}] {p['set']}：重錄 {p['slices']} 片", flush=True)
        record(p["dir"], ctx["content"])
    out = [f"\n完成 {len(todo)} 套。接著："] if todo else ["\n沒有要重錄的"]
    if fresh:
        out.insert(0, f"\n{len(fresh)} 套還沒錄音，只寫了 voice.json；之後照常錄音（錄音讀 voice.json）：")
        out[1:1] = [f"  uv run python -m src run results/sets/{p['set']} --text claude" for p in fresh]
    if todo:
        out.append(f"  uv run python -m src recheck {' '.join(p['set'] for p in todo)}")
        out += [f"  uv run python -m src listen results/sets/{p['set']} --text claude" for p in todo]
        if follow:
            out += ["換過的題組用在這些完整考卷，要重組：", *follow]
    return {"stdout": "\n".join(out)}
