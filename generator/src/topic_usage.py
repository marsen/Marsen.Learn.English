"""topic-usage：反查一個主題被哪些題組、完整考卷用到；主題檔改過之後，標出哪些題組的快照和目前主題檔不一致（#317）。

只讀：不寫任何檔、不呼叫 save_meta、不碰 results/。設計在 docs/317-…/designs/design.md。

- 找：每個 results 位置的 sets/*/skeleton.json（topic 是這個 id 的）、exams/*/exam.json、out/exams/*/set.json。
- 比：把快照（content.json）裡的主題換成目前主題檔，其他（骨架、plan、配方、設定）都用這套題自己的，
  重算每一步用到主題的那一份輸入（骨架合不合、選角、plan 的 prompt、題目卷、稿子的 prompt、錄音播報），和用快照算的比。
  比的是步驟函式算出來的東西，不另外維護「哪些欄位有影響」的清單。
- 欄位差異（逐欄位比快照和主題檔）只用來告訴人改了哪裡，分「相關」「不影響這套」。
"""
import json
import re
import shlex
from datetime import datetime, timezone
from pathlib import Path

from .content import SNAPSHOT
from .core.artifact import hash_of
from .core.choice import is_choice
from .core.jsonio import read_json
from .core.locale import declared_country, host_of, locale_of
from .core.meta import iso
from .core.notes import ai_notes
from .core.template import fields_of
from .errors import StepError
from .exam import TEST_TITLE, exam_id_of
from .paths import ROOT, content_dir, results_dir
from .steps.base import Step
from .steps.paper import build_paper
from .steps.plan import build_plan_prompt, too_big
from .steps.script import build_script_prompt
from .steps.speak import section_options
from .steps.validate import skeleton_topic_problems

# 用到主題的步驟，照流程順序；「最早影響到哪一步」照這個順序找
STEP_ORDER = ("skeleton", "cast", "plan", "paper", "script", "speak")
STEP_LABEL = {"skeleton": "骨架", "cast": "選角", "plan": "plan", "paper": "題目卷", "script": "稿子", "speak": "錄音播報"}
REDO_LABEL = {"skeleton": "骨架不合，要重抽一套新的", "cast": "要重新選角、從 plan 重出", "plan": "從 plan 重出",
              "paper": "從題目卷重組（盲答、審稿跟著重跑）", "script": "從稿子重寫", "speak": "只要重錄"}
STATES = ("same", "unaffected", "inconsistent", "variant_deleted", "topic_deleted", "no_snapshot")
STATE_LABEL = {"same": "一致", "unaffected": "有差異，這套沒影響", "inconsistent": "不一致", "variant_deleted": "情境已刪",
               "topic_deleted": "來源已刪", "no_snapshot": "沒有快照"}
NEEDS_REDO = ("inconsistent", "variant_deleted")             # 要重產（原地重做或重抽）的狀態
CHANGE_LABEL = {"added": "新增", "removed": "刪除", "changed": "改了", "reordered": "順序改了"}
CLI = "uv run python -m src"


# ---------------------------------------------------------------- 主題、位置

def all_topics(content):
    """content 裡四個 section 的主題攤平成一個清單。"""
    return [*content["topics"], *(t for s in (content.get("sections") or {}).values() for t in s["topics"])]


def topics_dir():
    return content_dir() / "topics"


def topic_file(topic_id):
    """主題 id 對應的主題檔（檔名就是 id）；沒有就回傳 None。"""
    f = topics_dir() / f"{topic_id}.json"
    return f if f.exists() else None


def resolve_root(p):
    """位置參數：results 資料夾（底下有 sets/、exams/ 或 out/），或 checkout 根目錄（底下有 results/）。不是就回傳 None。"""
    p = Path(p).expanduser().resolve()
    if any((p / n).is_dir() for n in ("sets", "exams", "out")):
        return p
    if (p / "results").is_dir():
        return (p / "results").resolve()
    return None


def resolve_roots(paths):
    """位置參數 → results 資料夾清單（去重複，保留順序）；沒給就用 results_dir()。認不出的位置丟 StepError（結束碼 2）。"""
    if not paths:
        return [results_dir()]
    out = []
    for p in paths:
        r = resolve_root(p)
        if r is None:
            raise StepError(f"{p} 不是 results 資料夾（底下要有 sets/、exams/ 或 out/），也不是底下有 results/ 的 checkout", 2)
        if r not in out:
            out.append(r)
    return out


# ---------------------------------------------------------------- 讀題組

def _read(d, name):
    f = Path(d) / name
    return read_json(f) if f.exists() else None


def _parse(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00")) if t else None


def _mtime(f):
    return datetime.fromtimestamp(Path(f).stat().st_mtime, tz=timezone.utc)


def last_step_at(meta):
    """題組最後一步的時間：meta.json 各階段 at 最晚的那個（沒有就是 None）。"""
    times = [_parse(s.get("at")) for s in ((meta or {}).get("stages") or {}).values() if isinstance(s, dict) and s.get("at")]
    return max(times) if times else None


def root_of_set(d):
    """題組所屬的 results 資料夾：<results>/sets/<id> 的 <results>；不是這個形狀就是 None。"""
    d = Path(d)
    return d.parent.parent if d.parent.name == "sets" else None


def bundle_of(d, skeleton, meta):
    """打包狀態。單選、配對不單獨打包（看完整考卷）；Section 1、4 看 out/<id>/set.json 在不在、比題組舊不舊。"""
    if is_choice(skeleton["slots"]):
        return {"kind": "exam_only"}
    root = root_of_set(d)
    f = root / "out" / Path(d).name / "set.json" if root else None
    if not f or not f.exists():
        return {"kind": "single", "path": None}
    at, last = _mtime(f), last_step_at(meta)
    return {"kind": "single", "path": str(f), "bundled_at": iso(at), "older_than_set": bool(last and at < last)}


def set_info(d):
    """一套題組的摘要（AC-1）：編號、section、情境、抽題日期、進度（meta.json 的 status，只讀不重算）、打包狀態。"""
    d = Path(d)
    skeleton, meta = read_json(d / "skeleton.json"), _read(d, "meta.json")
    return {"set_id": d.name, "path": str(d), "topic": skeleton["topic"], "section": skeleton.get("ielts_section", 1),
            "variant": skeleton.get("variant"), "created_at": (meta or {}).get("created_at"), "progress": (meta or {}).get("status"),
            "bundle": bundle_of(d, skeleton, meta)}


def find_sets(root):
    """一個 results 位置的題組資料夾（sets/*/skeleton.json）。不看 sets-backup-* 這類備份資料夾。"""
    return [f.parent for f in sorted((Path(root) / "sets").glob("*/skeleton.json"))]


# ---------------------------------------------------------------- 欄位差異（只給人看）

def _key(item):
    if isinstance(item, dict):
        for k in ("id", "field_id", "label"):
            if k in item:
                return str(item[k])
    return None


def _keyed(items):
    """陣列照 id／field_id／label 對齊；同一個鍵出現兩次，第二個起加 #2、#3。"""
    out, seen = {}, {}
    for it in items:
        k = _key(it)
        seen[k] = seen.get(k, 0) + 1
        out[k if seen[k] == 1 else f"{k}#{seen[k]}"] = it
    return out


def _alignable(items):
    return bool(items) and all(_key(i) is not None for i in items)


def field_changes(old, new, path=""):
    """逐欄位比：[(路徑, added|removed|changed|reordered)]。陣列裡是物件的照 id 對齊（不照位置）。"""
    out = []
    if isinstance(old, dict) and isinstance(new, dict):
        for k in [*old, *(k for k in new if k not in old)]:
            p = f"{path}.{k}" if path else k
            if k not in new:
                out.append((p, "removed"))
            elif k not in old:
                out.append((p, "added"))
            else:
                out += field_changes(old[k], new[k], p)
    elif isinstance(old, list) and isinstance(new, list) and _alignable(old) and _alignable(new):
        o, n = _keyed(old), _keyed(new)
        for k in [*o, *(k for k in n if k not in o)]:
            p = f"{path}[{k}]"
            if k not in n:
                out.append((p, "removed"))
            elif k not in o:
                out.append((p, "added"))
            else:
                out += field_changes(o[k], n[k], p)
        common_o, common_n = [k for k in o if k in n], [k for k in n if k in o]
        if common_o != common_n:
            out.append((path, "reordered"))
    elif old != new:
        out.append((path, "changed"))
    return out


_STYLES = "form.section_styles."
_ITEM = re.compile(r"^(variants|fields_pool|form\.rows)\[([^\]]+)\]")


def is_related(path, skeleton, old, new):
    """這個欄位跟這套題有沒有關係：別的情境、沒抽到的欄位和表格列不相關；其他（主題層的欄位、抽到的、printed 列）都相關。"""
    chosen = {s["field_id"] for s in skeleton["slots"]}
    rows = [*((old or {}).get("form") or {}).get("rows", []), *((new or {}).get("form") or {}).get("rows", [])]

    def row_related(row):
        return "printed" in row or bool(set(fields_of(row)) & chosen)

    if path.startswith(_STYLES):                              # 分段樣式照段標題：這套的列有在那一段才相關
        name = path[len(_STYLES):]
        return any(r.get("section") == name and row_related(r) for r in rows)
    m = _ITEM.match(path)
    if not m:
        return True
    kind, key = m.group(1), m.group(2).split("#")[0]
    if kind == "variants":
        return key == skeleton.get("variant")
    if kind == "fields_pool":
        return key in chosen
    row = next((r for r in rows if _key(r) == key), None)
    return bool(row) and row_related(row)


def split_fields(old, new, skeleton):
    related, unrelated = [], []
    for p, change in field_changes(old, new):
        (related if is_related(p, skeleton, old, new) else unrelated).append({"path": p, "change": change})
    return {"related": related, "unrelated": unrelated}


# ---------------------------------------------------------------- 影響判斷（重算每一步會看到的輸入）

def _outcome(fn, topic):
    try:
        return True, fn(topic)
    except Exception as e:  # noqa: BLE001  主題缺欄位等等：任何錯誤都當成「算出來的東西」
        return False, f"{type(e).__name__}: {e}"


def _step_changed(fn, old, new):
    """用快照的主題、目前的主題各算一次。回傳 None（一樣）或原因。目前主題算不出來（例如拿掉了那一步要的欄位）當有影響。"""
    ok_old, a = _outcome(fn, old)
    ok_new, b = _outcome(fn, new)
    if ok_old and ok_new:
        return None if a == b else "變了"
    if not ok_new:
        return None if not ok_old and a == b else f"用目前的主題檔算不出來（{b}）"   # 快照也出同一個錯：不是這次改主題造成的
    return "變了"


def skeleton_problems(skeleton, plan, old, new):
    """骨架還合不合目前的主題（validate V13 同一套規則；快照本來就有的問題不算），加上新加的 max_value：答案沒超過就不算（D14）。"""
    if is_choice(skeleton["slots"]) or ai_notes(skeleton):     # 不看欄位池：單選、配對，和筆記表由 AI 寫的（#405）
        return []
    if "fields_pool" not in new:
        return ["主題檔沒有欄位池（fields_pool）"]
    before = set(skeleton_topic_problems(skeleton, old)) if "fields_pool" in old else set()
    out = [m for m, _ in skeleton_topic_problems(skeleton, new) if (m, _) not in before]
    pool = {f["field_id"]: f for f in new["fields_pool"]}
    answers = {a["question_id"]: a for a in (plan or {}).get("answers", [])}
    for s in skeleton["slots"]:
        top = (pool.get(s["field_id"]) or {}).get("max_value")
        if not top or top == s.get("max_value"):
            continue
        if s["question_id"] not in answers:
            out.append(f"欄位 {s['field_id']} 現在有上限 {top}，還沒有 plan 可以對答案")
            continue
        a = answers[s["question_id"]]
        if too_big({"slots": [{**s, "max_value": top}]}, {"values": [{"question_id": s["question_id"], "answer": a["answer"]}]}):
            out.append(f"{s['question_id']} 的答案「{a['answer']}」超過欄位 {s['field_id']} 現在的上限 {top}")
    return out


def cast_problems(skeleton, new):
    """選角：目前主題要的國家、Host、說話者，和這套已經選好的角色比。沒選角的舊題組不比。"""
    cast = skeleton.get("cast")
    if not cast:
        return []
    out = []
    loc = locale_of(skeleton) or {}
    host = loc.get("host", "A")
    want = declared_country(new, skeleton.get("variant"))
    if want and loc.get("country") != want:
        accent = (cast.get(host) or {}).get("accent") or loc.get("country") or "不明"
        out.append(f"主題寫 {want}，這套的 Host 是 {accent}")
    if host_of(new) != host:
        out.append(f"主題的 Host 是 {host_of(new)}，這套的 Host 是 {host}")
    speakers = sorted(s["id"] for s in new.get("speakers", []))
    have = sorted(k for k in cast if k != "speller")
    if speakers != have:
        out.append(f"主題的說話者是 {'、'.join(speakers)}，這套選角的是 {'、'.join(have)}")
    return out


def compare_set(d, topics):
    """一套題組的快照和目前主題檔比對。topics 是目前的主題清單（測試可以塞改過的主題）。回傳 JSON 可序列化的 dict。"""
    d = Path(d)
    info = set_info(d)
    skeleton, plan, snap, meta = read_json(d / "skeleton.json"), _read(d, "plan.json"), _read(d, SNAPSHOT), _read(d, "meta.json")
    current = next((t for t in topics if t["id"] == skeleton["topic"]), None)
    r = {**info, "state": None, "redo_from": None, "steps_changed": [], "fields": {"related": [], "unrelated": []}, "reasons": []}
    if current is None:
        return {**r, "state": "topic_deleted", "reasons": [f"主題檔沒有 {skeleton['topic']}"]}
    if snap is None:
        fp = ((meta or {}).get("inputs") or {}).get("topic")
        same = fp == hash_of(current)
        return {**r, "state": "no_snapshot", "fingerprint_match": same,
                "reasons": ["舊題組沒有快照，跟著題庫走；" + ("主題指紋和目前主題檔一樣" if same else "主題指紋和目前主題檔不同，用 status 看哪些步驟過期")]}
    old, profile = snap["topic"], snap["profile"]
    r["fields"] = split_fields(old, current, skeleton)
    if not any(v["id"] == skeleton.get("variant") for v in current.get("variants", [])):
        return {**r, "state": "variant_deleted", "redo_from": "skeleton", "steps_changed": ["skeleton"],
                "reasons": [f"情境 {skeleton.get('variant')} 已經不在主題檔（目前的情境：{'、'.join(v['id'] for v in current.get('variants', []))}）"]}
    changed, reasons = [], []
    try:
        problems = skeleton_problems(skeleton, plan, old, current)
    except Exception as e:  # noqa: BLE001
        problems = [f"用目前的主題檔檢查骨架出錯（{type(e).__name__}: {e}）"]
    if problems:
        changed.append("skeleton")
        reasons += problems
    try:
        problems = cast_problems(skeleton, current)
    except Exception as e:  # noqa: BLE001  例如主題寫了沒有口音對應的國家
        problems = [f"用目前的主題檔檢查選角出錯（{type(e).__name__}: {e}）"]
    if problems:
        changed.append("cast")
        reasons += problems
    checks = {
        "plan": lambda t: build_plan_prompt(t, skeleton, profile),
        "paper": lambda t: build_paper(topic=t, plan=plan, skeleton=skeleton),
        "script": (lambda t: build_script_prompt(t, plan, profile)) if plan else None,
        "speak": lambda t: section_options(d, {"topics": [t], "profile": profile}, {}),
    }
    seen = []
    for step, fn in checks.items():
        why = _step_changed(fn, old, current) if fn else None
        if why:
            changed.append(step)
            seen.append(STEP_LABEL[step])
            if why != "變了":
                reasons.append(f"{STEP_LABEL[step]}：{why}")
    if seen:
        reasons.append(f"{'、'.join(seen)}看到的內容變了")
    if not changed:
        return {**r, "state": "same" if old == current else "unaffected"}
    steps = [s for s in STEP_ORDER if s in changed]
    return {**r, "state": "inconsistent", "redo_from": steps[0], "steps_changed": steps, "reasons": reasons}


# ---------------------------------------------------------------- 完整考卷

def find_exams(root):
    """一個 results 位置的完整考卷。exams/*/exam.json 為準（每段的 set_dir；路徑不存在就到同位置的 sets/<資料夾名> 找）；
    只有成品 out/exams/*/set.json 的，用每段的 source_set_id 到同位置的 sets/ 找。"""
    root = Path(root)
    found = {}

    def product_of(eid):
        f = root / "out" / "exams" / eid / "set.json"
        return f if f.exists() else None

    def locate(name, given=None):
        if given and (Path(given) / "skeleton.json").exists():
            return Path(given)
        alt = root / "sets" / name
        return alt if (alt / "skeleton.json").exists() else None

    def entry(eid, manifest, product, raw):
        prod = read_json(product) if product else None
        by_section = {s.get("ielts_section"): s for s in (prod or {}).get("sections", [])}
        sections = []
        for n, name, given in raw:
            p = locate(name, given)
            topic = read_json(p / "skeleton.json")["topic"] if p else (by_section.get(n) or {}).get("topic")
            sections.append({"section": n, "set_id": name, "set_path": str(p) if p else None, "topic": topic})
        return {"exam_id": eid, "root": str(root), "manifest": str(manifest) if manifest else None,
                "path": str(product) if product else None, "composed_at": iso(_mtime(product)) if product else None,
                "title": (prod or {}).get("title"), "section_titles": [s.get("title") for s in (prod or {}).get("sections", [])],
                "sections": sections}

    for f in sorted((root / "exams").glob("*/exam.json")):
        m = read_json(f)
        eid = f.parent.name
        raw = [(s.get("section"), Path(s["set_dir"]).name, s["set_dir"]) for s in m.get("sections", [])]
        found[eid] = entry(eid, f, product_of(eid), raw)
    for f in sorted((root / "out" / "exams").glob("*/set.json")):
        eid = f.parent.name
        if eid in found:
            continue
        raw = [(s.get("ielts_section"), s.get("source_set_id"), None) for s in read_json(f).get("sections", [])]
        found[eid] = entry(eid, None, f, raw)
    return list(found.values())


# ---------------------------------------------------------------- 重產指令

def _q(p):
    return shlex.quote(str(p))


def command(root, *parts):
    """一行指令；位置不是 results_dir() 的，前面加 QG_RESULTS=<位置>，打包、合成的成品才會寫回同一個 results。"""
    prefix = "" if root is None or Path(root) == results_dir() else f"QG_RESULTS={_q(root)} "
    return prefix + " ".join([CLI, *parts])


def set_commands(r, topic, current_variants):
    """一套題組的重產指令（第 5 節的對照表）。來源已刪、沒有快照、一致、沒影響都不印。"""
    if r["state"] not in NEEDS_REDO:
        return []
    root, p = root_of_set(r["path"]), _q(r["path"])
    if r["redo_from"] == "skeleton":
        variant = r["variant"] if r["state"] != "variant_deleted" else f"<從 {'、'.join(current_variants) or '（沒有情境）'} 選一個>"
        seed = read_json(Path(r["path"]) / "skeleton.json").get("seed")
        return [command(root, "run", "--new", "--section", str(r["section"]), "--topic", topic,
                        "--variant", _q(variant), "--seed", str(seed), "--text", "claude")]
    note = _q(f"主題 {topic} 改過，同步快照（topic-usage）")
    cmds = [command(root, "snapshot", p, "--refresh-topic")]
    if r["redo_from"] == "cast":
        cmds.append(command(root, "cast", p, "--recast"))
    cmds.append(command(root, "accept", p, "skeleton", "--note", note))
    frm = "plan" if r["redo_from"] == "cast" else r["redo_from"]
    cmds.append(command(root, "run", p, "--from", frm, "--force", *([] if frm == "speak" else ["--text", "claude"])))
    return cmds


def default_titles(exam):
    """exam 不給 --title 時的舊標題：各段主題串起來再帶考卷編號（#287 之前不帶編號，兩種都算）。#322 之後是 Test NNN，另外判斷。"""
    joined = " · ".join(t or "" for t in exam["section_titles"])
    return {joined, f"{joined} ({exam['exam_id']})"}


# ---------------------------------------------------------------- 整理結果

def usage(topic_id, roots, topics):
    """給主題 id：每個位置的題組、完整考卷、比對結果、重產指令（JSON 可序列化）。"""
    current = next((t for t in topics if t["id"] == topic_id), None)
    variants = [v["id"] for v in (current or {}).get("variants", [])]
    cache = {}

    def compared(path):
        path = str(Path(path).resolve())
        if path not in cache:
            cache[path] = compare_set(path, topics)
            cache[path]["commands"] = set_commands(cache[path], topic_id, variants)
        return cache[path]

    out_roots = []
    for root in roots:
        sets = [compared(str(d)) for d in find_sets(root) if read_json(d / "skeleton.json")["topic"] == topic_id]
        exams = []
        for e in find_exams(root):
            if not any(s["topic"] == topic_id for s in e["sections"]):
                continue
            secs, newer = [], False
            for s in e["sections"]:
                mine = s["topic"] == topic_id
                c = compared(s["set_path"]) if mine and s["set_path"] else None
                secs.append({**s, "state": (c["state"] if c else "missing") if mine else None})
                if s["set_path"] and e["composed_at"]:
                    last = last_step_at(_read(s["set_path"], "meta.json"))
                    newer = newer or bool(last and last > _parse(e["composed_at"]))
            redo = [s for s in secs if s["state"] in NEEDS_REDO]
            e = {**e, "sections": secs, "composed": e["path"] is not None, "newer_set": newer,
                 "needs_recompose": bool(redo) or newer or e["path"] is None}
            e["commands"], e["notes"] = exam_commands(e, redo, compared)
            exams.append(e)
        out_roots.append({"path": str(root), "sets": sets, "exams": exams})
    title = (current or {}).get("title")
    section = (current or {}).get("section", 1) if current else next((s["section"] for r in out_roots for s in r["sets"]), None)
    return {"topics_dir": str(topics_dir()), "topic_file": str(topic_file(topic_id)) if topic_file(topic_id) else None,
            "topic": topic_id, "topic_exists": current is not None, "title": title, "section": section, "variants": variants,
            "run_in": str(ROOT), "roots": out_roots}


def exam_commands(e, redo, compared):
    """考卷裡任一段要重產：先列那幾段（不在這次列的位置裡的題組也列），最後一行 exam 重組。"""
    if not redo:
        return [], []
    cmds, notes, fresh = [], [], False
    for s in redo:
        cmds += compared(s["set_path"])["commands"]
    paths = []
    for s in sorted(e["sections"], key=lambda s: s["section"] or 0):
        c = compared(s["set_path"]) if s["state"] in NEEDS_REDO else None
        if c and c["redo_from"] == "skeleton":
            paths.append(f"<新的 S{s['section']} 題組>")
            fresh = True
        else:
            paths.append(_q(s["set_path"]) if s["set_path"] else f"<S{s['section']} {s['set_id']} 找不到>")
    ids = [s["set_id"] for s in sorted(e["sections"], key=lambda s: s["section"] or 0)]
    # 改版一律沿用原本的考卷編號（#355）：重抽的段落換了題組，算出來的編號會變，所以帶 --id
    extra = [] if not fresh and e["exam_id"] == exam_id_of(ids) else ["--id", e["exam_id"]]
    cmds.append(command(e["root"], "exam", *paths, *extra))
    if fresh:
        notes.append("重抽的段落是新題組，帶 --id 沿用原本的考卷編號（#355）")
    if e["title"] and e["section_titles"] and e["title"] not in default_titles(e) and not TEST_TITLE.fullmatch(e["title"]):
        notes.append(f"原本的標題是另外給的（{e['title']}），要沿用就自己補 --title")
    notes.append("網站上先下架，滿 1 小時再上傳同編號覆蓋，覆蓋後回到待審（docs/set-overwrite.md）")
    return cmds, notes


def overview(roots, topics):
    """不給主題 id：每個主題一行（題組幾套、不一致幾套、沒快照幾套、考卷幾份），加上被題組用到、但主題檔已經沒有的主題。"""
    rows = {t["id"]: {"topic": t["id"], "section": t.get("section", 1), "exists": True, "sets": 0, "inconsistent": 0, "no_snapshot": 0, "exams": 0}
            for t in topics}
    for root in roots:
        for d in find_sets(root):
            r = compare_set(d, topics)
            row = rows.setdefault(r["topic"], {"topic": r["topic"], "section": r["section"], "exists": False,
                                               "sets": 0, "inconsistent": 0, "no_snapshot": 0, "exams": 0})
            row["sets"] += 1
            row["inconsistent"] += r["state"] in (*NEEDS_REDO, "topic_deleted")
            row["no_snapshot"] += r["state"] == "no_snapshot"
        for e in find_exams(root):
            for tid in {s["topic"] for s in e["sections"] if s["topic"]}:
                rows.setdefault(tid, {"topic": tid, "section": None, "exists": False, "sets": 0, "inconsistent": 0, "no_snapshot": 0, "exams": 0})
                rows[tid]["exams"] += 1
    ordered = sorted(rows.values(), key=lambda r: (not r["exists"], r["section"] or 0, r["topic"]))
    return {"topics_dir": str(topics_dir()), "roots": [str(r) for r in roots], "topics": ordered}


# ---------------------------------------------------------------- 給人看的格式

def _date(t):
    return t[:10] if t else "—"


def _fields_text(items):
    return "、".join(f"{i['path']}（{CHANGE_LABEL[i['change']]}）" for i in items)


def _bundle_text(b):
    if b["kind"] == "exam_only":
        return "不單獨打包（單選、配對）"
    if not b.get("path"):
        return "沒打包"
    return f"已打包 {_date(b['bundled_at'])}" + ("，成品比題組舊，要重新打包" if b.get("older_than_set") else "")


def _set_lines(r):
    lines = [f"    {r['set_id']}  情境 {r['variant']}  抽題 {_date(r['created_at'])}  進度 {r['progress'] or '—'}  {_bundle_text(r['bundle'])}"]
    st = r["state"]
    if st == "inconsistent":
        lines.append(f"      不一致，{REDO_LABEL[r['redo_from']]}")
    elif st in ("same", "unaffected"):
        lines.append(f"      {STATE_LABEL[st]}" + ("（相關欄位有差異，這套看到的內容沒變）" if st == "unaffected" and r["fields"]["related"] else ""))
    else:
        lines.append(f"      {STATE_LABEL[st]}" + ("，要重抽一套新的" if st == "variant_deleted" else ""))
    lines += [f"      {x}" for x in r["reasons"]]
    if r["fields"]["related"]:
        lines.append(f"      相關欄位：{_fields_text(r['fields']['related'])}")
    if r["fields"]["unrelated"]:
        lines.append(f"      不影響這套：{_fields_text(r['fields']['unrelated'])}")
    return lines


def _exam_lines(e, topic_id):
    when = f"已合成 {_date(e['composed_at'])}" if e["composed"] else "沒合成完"
    lines = [f"    {e['exam_id']}  {len(e['sections'])} 段  {when}  {e['path'] or e['manifest']}"]
    others = []
    for s in e["sections"]:
        if s["state"] is None:
            others.append(f"S{s['section']}")
            continue
        label = "題組找不到" if s["state"] == "missing" else STATE_LABEL[s["state"]]
        lines.append(f"      S{s['section']} {s['set_id']} {label}")
    if others:
        lines[-1] += f"（{'、'.join(others)} 是別的主題，不在這次比對）"
    if e["newer_set"]:
        lines.append("      有段落的題組比成品新，要重組")
    return lines


def format_usage(u):
    head = f"主題 {u['topic']}" + (f"（Section {u['section']}「{u['title']}」）" if u["topic_exists"] else "（主題檔已經沒有這個 id：來源已刪）")
    lines = [head, f"比對的主題檔：{u['topic_file'] or u['topics_dir'] + '（沒有這個主題）'}"]
    commands = []
    for r in u["roots"]:
        lines += ["", r["path"]]
        bad = sum(1 for s in r["sets"] if s["state"] in (*NEEDS_REDO, "topic_deleted"))
        lines.append(f"  題組（{len(r['sets'])} 套" + (f"，{bad} 套不一致" if bad else "") + "）" if r["sets"] else "  題組：沒有")
        for s in r["sets"]:
            lines += _set_lines(s)
            if s["commands"]:
                commands.append((r["path"], s["set_id"], REDO_LABEL[s["redo_from"]], s["commands"]))
        redo = sum(1 for e in r["exams"] if e["needs_recompose"])
        lines.append(f"  完整考卷（{len(r['exams'])} 份" + (f"，{redo} 份要重組" if redo else "") + "）" if r["exams"] else "  完整考卷：沒有")
        for e in r["exams"]:
            lines += _exam_lines(e, u["topic"])
            if e["commands"]:
                listed = {c for *_, cs in commands for c in cs}
                commands.append((r["path"], f"考卷 {e['exam_id']}", "題組都重產完，再重組完整考卷",
                                 [c for c in e["commands"] if c not in listed] + [f"# {n}" for n in e["notes"]]))
    if commands:
        lines += ["", f"重產指令（在 {u['run_in']} 執行）"]
        root = None
        for where, name, why, cmds in commands:
            if where != root:
                root = where
                lines.append(f"  {where}")
            lines.append(f"    # {name}：{why}")
            lines += [f"    {c}" for c in cmds]
    if not u["topic_exists"] and any(r["sets"] or r["exams"] for r in u["roots"]):
        lines += ["", "主題檔已經沒有這個主題，不印重產指令；換主題重組是 #316 之後的事"]
    return "\n".join(lines)


def format_overview(o):
    lines = [f"比對的主題檔：{o['topics_dir']}", f"位置：{'、'.join(o['roots'])}", "",
             f"{'主題'.ljust(26)}Section  題組  不一致  沒快照  考卷"]
    deleted = [r for r in o["topics"] if not r["exists"]]
    for r in o["topics"]:
        if r["exists"]:
            lines.append(f"{r['topic'].ljust(28)}{str(r['section']).ljust(9)}{str(r['sets']).ljust(6)}{str(r['inconsistent']).ljust(8)}{str(r['no_snapshot']).ljust(8)}{r['exams']}")
    if deleted:
        lines += ["", "被題組或考卷用到、但主題檔已經沒有（來源已刪）："]
        lines += [f"  {r['topic']}  題組 {r['sets']} 套、考卷 {r['exams']} 份" for r in deleted]
    return "\n".join(lines)


# ---------------------------------------------------------------- 指令

def _run(ctx):
    args, flags = list(ctx["args"]), ctx["flags"]
    if isinstance(flags.get("json"), str):               # topic-usage --json <位置>：parse_args 把位置當成 --json 的值
        args.append(flags["json"])
    as_json = "json" in flags
    unknown = [k for k in flags if k != "json"]
    if unknown:
        raise StepError(f"不認得的參數：{'、'.join('--' + k for k in unknown)}\n用法：topic-usage [<主題 id>] [<results 資料夾>…] [--json]", 2)
    ids = [a for a in args if "/" not in a and not Path(a).expanduser().is_dir()]      # 主題 id 不是路徑；放在哪個位置都行
    if len(ids) > 1:
        raise StepError(f"只能給一個主題 id（{'、'.join(ids)}）；位置要是存在的資料夾", 2)
    topic_id = ids[0] if ids else None
    if topic_id:
        args.remove(topic_id)
    roots = resolve_roots(args)
    topics = all_topics(ctx["content"])
    if topic_id:
        u = usage(topic_id, roots, topics)
        return {"stdout": json.dumps(u, ensure_ascii=False, indent=2) if as_json else format_usage(u)}
    o = overview(roots, topics)
    return {"stdout": json.dumps(o, ensure_ascii=False, indent=2) if as_json else format_overview(o)}


topic_usage = Step(name="topic-usage", kind="command", needs=[], produces=[], run=_run)
