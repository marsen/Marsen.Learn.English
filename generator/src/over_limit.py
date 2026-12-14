"""over-limit：掃已經做好的題組，列出超過說明字數上限的可接受答案（#312）。

只讀：不改任何檔。用的是打包同一套判斷（core/answer.py 的 drop_over_limit），看的是完整答案清單
（plan 的可接受答案＋answer_fix 補的＋冠詞寫法，跟打包出去的一樣）。每一筆標出重新打包時會怎麼處理（#309）：
drop＝標準答案在上限內，重新打包（或 exam 重組）時自動剔除；block＝標準答案本身也超過，打包會擋下、要重做 plan。

- 成品：任何一層底下的 set.json。題組（2.x）看 paper 的說明；完整考卷（3.x）每一段看自己題目卷的說明。
  直接掃打包出去的檔案，不管它是從哪個工作資料夾、什麼時候打包的。
- 工作資料夾：任何一層底下同時有 plan.json、paper.json 的資料夾，照打包的方式組出完整答案清單再看。
"""
import json
from pathlib import Path

from .core.answer import drop_over_limit, full_key, instruction_limit, read_fixes
from .core.jsonio import read_json
from .errors import StepError
from .paths import results_dir
from .steps.base import Step


def _hits(key, limit):
    """[{question_id, form, limit, action}]：action 是 drop（重新打包自動剔除）或 block（打包擋下）。"""
    _, dropped, stuck = drop_over_limit(key, limit)
    return [*[{"question_id": x["question_id"], "form": x["form"], "limit": limit, "action": "drop"} for x in dropped],
            *[{"question_id": q, "form": x, "limit": limit, "action": "block"} for q, x in stuck]]


def _limit_of_blocks(paper):
    """完整考卷一段的題目卷：填空題包在 form 區塊裡，說明在 form 上；單選、配對沒有字數上限。"""
    limits = [instruction_limit(b["form"]) for b in paper.get("blocks", []) if b.get("type") == "form" and b.get("form")]
    return min(limits, default=float("inf"))


def bundle_over_limit(set_json):
    """打包好的 set.json（題組或完整考卷）裡超字數的可接受答案：[{section, question_id, form, limit}]。
    section 只有完整考卷才有（題號已經是整份考卷的編號），單一題組是 None。"""
    if "sections" in set_json:
        parts = [(s.get("ielts_section"), s["answers"], _limit_of_blocks(s["paper"])) for s in set_json["sections"]]
    else:
        parts = [(None, set_json["answers"], instruction_limit(set_json["paper"]))]
    return [{"section": n, **h} for n, answers, limit in parts for h in _hits(answers, limit)]


def workdir_over_limit(d):
    """工作資料夾照打包的方式組出完整答案清單，回傳超字數的可接受答案：[{question_id, form, limit}]。"""
    d = Path(d)
    paper, plan = read_json(d / "paper.json"), read_json(d / "plan.json")
    limit = instruction_limit(paper)
    return _hits(full_key(plan, paper, read_fixes(d)), limit)


def _bundles(root):
    return sorted(p for p in root.rglob("set.json") if p.is_file())


def _workdirs(root):
    return sorted(p.parent for p in root.rglob("plan.json") if (p.parent / "paper.json").is_file())


def scan(roots):
    """回傳 {"hits": [...], "bundles": 掃了幾個 set.json, "workdirs": 掃了幾個工作資料夾, "unreadable": [...]}。"""
    hits, unreadable, nb, nw = [], [], 0, 0
    for root in roots:
        for f in _bundles(root):
            try:
                sj = read_json(f)
                found = bundle_over_limit(sj)
            except (ValueError, KeyError, TypeError) as e:
                unreadable.append({"path": str(f), "reason": f"{type(e).__name__}: {e}"})
                continue
            nb += 1
            hits += [{"kind": "bundle", "path": str(f), "set_id": sj.get("set_id"), **h} for h in found]
        for d in _workdirs(root):
            try:
                found = workdir_over_limit(d)
            except (ValueError, KeyError, TypeError) as e:
                unreadable.append({"path": str(d), "reason": f"{type(e).__name__}: {e}"})
                continue
            nw += 1
            hits += [{"kind": "workdir", "path": str(d), "set_id": d.name, "section": None, **h} for h in found]
    return {"hits": hits, "bundles": nb, "workdirs": nw, "unreadable": unreadable}


def _limit_text(n):
    return "沒有上限" if n == float("inf") else f"{n} 字"


ACTION_TEXT = {"drop": "重新打包時自動剔除", "block": "標準答案也超過，要重做 plan"}


def format_scan(r, roots):
    lines = [f"掃描位置：{'、'.join(map(str, roots))}",
             f"成品 set.json {r['bundles']} 個、工作資料夾 {r['workdirs']} 個；超字數的可接受答案 {len(r['hits'])} 個"]
    for kind, title in (("bundle", "成品（set.json）"), ("workdir", "工作資料夾（plan.json＋answer_fix.json）")):
        rows = [h for h in r["hits"] if h["kind"] == kind]
        if rows:
            lines += ["", f"{title}："]
            for h in rows:
                sec = f"Section {h['section']} " if h["section"] else ""
                lines.append(f"  {h['set_id']}  {sec}{h['question_id']}「{h['form']}」上限 {_limit_text(h['limit'])}  {ACTION_TEXT[h['action']]}  {h['path']}")
    if r["unreadable"]:
        lines += ["", "讀不了（略過）："] + [f"  {u['path']}：{u['reason']}" for u in r["unreadable"]]
    return "\n".join(lines)


def _run(ctx):
    args, flags = list(ctx["args"]), ctx["flags"]
    if isinstance(flags.get("json"), str):               # over-limit --json <位置>：parse_args 把位置當成 --json 的值
        args.append(flags["json"])
    unknown = [k for k in flags if k != "json"]
    if unknown:
        raise StepError(f"不認得的參數：{'、'.join('--' + k for k in unknown)}\n用法：over-limit [<資料夾>…] [--json]", 2)
    roots = [Path(a).expanduser().resolve() for a in args] or [results_dir()]
    missing = [str(p) for p in roots if not p.is_dir()]
    if missing:
        raise StepError(f"找不到資料夾：{'、'.join(missing)}", 2)
    r = scan(roots)
    out = json.dumps({**r, "hits": [{**h, "limit": None if h["limit"] == float("inf") else h["limit"]} for h in r["hits"]]},
                     ensure_ascii=False, indent=2) if "json" in flags else format_scan(r, roots)
    return {"stdout": out}


over_limit = Step(name="over-limit", kind="command", needs=[], produces=[], run=_run)
