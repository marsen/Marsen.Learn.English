"""指令：prompt、assemble、generate、preview、status、accept、stamp — 查看與維護題組，不屬於流程步驟。
指令和步驟用同一種介面（name、kind、run(ctx)），所以由同一個 runner 執行。"""
import sys
import webbrowser
from pathlib import Path

from .core.answer import dropped_text
from .core.blocked import open_items
from .core.jsonio import dumps, read_json, write_json
from .core.meta import accept as accept_stage
from .core.meta import check_chain, has_meta, load_meta, new_meta, read_set, save_meta, stamp
from .core.preview import render_preview
from .errors import AssembleError, ProviderError, RetryLimitError, StepError
from .pipeline import ASSEMBLE_KINDS, PROMPT_KINDS, apply_response, build_prompt, run_text_step
from .providers.text import get_text_provider
from .steps.base import Step
from .steps.blind_compare import compare_blind
from .steps.paper import build_paper
from .steps.validate import validate


def _guard(fn):
    def wrapped(ctx):
        try:
            return fn(ctx)
        except RetryLimitError as e:
            raise StepError(str(e), 1, event=getattr(e, "event", None))
        except AssembleError as e:
            raise StepError(f"組裝失敗：{e}", 1, event=getattr(e, "event", None))
        except ProviderError as e:
            raise StepError(str(e), 1, event=e.event)

    return wrapped


def _prompt(ctx):
    args, flags = ctx["args"], ctx["flags"]
    kind = args[0] if args else None
    d = args[1] if len(args) > 1 else None
    if kind not in PROMPT_KINDS or not d:
        raise StepError("用法：prompt plan|script|blind <set 資料夾> [--out 檔案]", 2)
    text = build_prompt(kind, Path(d).resolve(), ctx["content"])
    if flags.get("out"):
        Path(flags["out"]).write_text(text, encoding="utf-8")
        return {"stderr": [f"已寫入 {flags['out']}"]}
    sys.stdout.write(text)
    return {}


@_guard
def _assemble(ctx):
    args, flags = ctx["args"], ctx["flags"]
    kind, d, file = (args + [None, None, None])[:3]
    if kind not in ASSEMBLE_KINDS or not d or not file:
        raise StepError("用法：assemble plan|script|check|ai_review|review_filter <set 資料夾> <AI 回覆.json> [--model 名稱] [--force]", 2)
    out = apply_response(Path(d).resolve(), kind, read_json(Path(file).resolve()), model=flags.get("model", "unspecified"), mode="manual", force=flags.get("force") is True)
    return {"stdout": f"已寫入 {out}" + _dropped_note(out)}


def _dropped_note(file):
    """plan 剔除了超字數的可接受答案（#309）：寫入後順便講出來，不只躺在 plan.json 裡。"""
    file = Path(file)
    if file.name != "plan.json":
        return ""
    dropped = read_json(file).get("dropped_accepted") or []
    return "".join(f"\n  {dropped_text(x)}" for x in dropped)


@_guard
def _generate(ctx):
    args, flags = ctx["args"], ctx["flags"]
    kind = args[0] if args else None
    d = args[1] if len(args) > 1 else None
    if kind not in PROMPT_KINDS or not d:
        raise StepError("用法：generate plan|script|blind|ai_review|review_filter <set 資料夾> [--text manual] [--model 名稱] [--force]", 2)
    try:
        provider = get_text_provider(flags.get("text", "manual"), model=flags.get("model"))
    except ValueError as e:
        raise StepError(str(e), 2)
    out = run_text_step(provider, kind, Path(d).resolve(), ctx["content"], model=flags.get("model"), force=flags.get("force") is True)
    # 等人貼回覆時以結束碼 3 結束，方便腳本判斷「還沒做完」
    if out["status"] == "pending":
        return {"stdout": out["instructions"], "exit_code": 3, "event": out["event"]}
    return {"stdout": f"已寫入 {out['file']}（{out['provider']}）" + _dropped_note(out["file"]), "event": out["event"]}


def _preview(ctx):
    """產生 preview.html：把目前有的檔案畫成一頁，隨時可以看中間產出。"""
    d = Path(ctx["args"][0]).resolve()

    def load(n):
        return read_json(d / n) if (d / n).exists() else None

    skeleton = load("skeleton.json")
    paper = load("paper.json") or build_paper(topic=next(t for t in ctx["content"]["topics"] if t["id"] == skeleton["topic"]), skeleton=skeleton)
    audio = "audio/full.mp3" if (d / "audio" / "full.mp3").exists() else None      # 有錄音才放播放器
    from .listen import listen_result
    (d / "preview.html").write_text(render_preview(paper, skeleton, load("plan.json"), load("script.json"), audio=audio, listen=listen_result(d)), encoding="utf-8")
    if ctx["flags"].get("open") is True:
        webbrowser.open((d / "preview.html").as_uri())
    return {"stdout": f"已寫入 {d / 'preview.html'}" + ("" if audio else "（還沒有錄音，沒有播放器）")}


def _status(ctx):
    """看整條指紋鏈：哪個階段最新、過期、缺少、有警示。"""
    d = Path(ctx["args"][0]).resolve()
    if not has_meta(d):
        raise StepError("沒有 meta.json（用 stamp 補登記）", 2)
    meta = load_meta(d)
    chain = check_chain(meta, read_set(d), ctx["content"])
    mark = {"ok": "最新", "stale": "過期", "missing": "尚無", "failed": "未過", "warned": "有警示"}
    state = save_meta(d, meta, read_set(d), None, ctx["content"])["status"]
    from .paths import out_dir
    if state == "voiced" and (out_dir() / d.name / "set.json").exists():
        state = "bundled"
    lines = [f"{meta['set_id']}  進度：{state}  重寫次數 plan {meta['retries']['plan']} / script {meta['retries']['script']}"]
    for o in chain:
        s = meta["stages"].get(o["stage"])
        model = f"  [{s['model']}]" if s and s.get("model") else ""
        edits = f"  手動修改 {len(s['edits'])} 次" if s and s.get("edits") else ""
        lines.append(f"  {o['stage'].ljust(9)} {mark[o['state']].ljust(4)} {o['reason']}{model}{edits}")
    return {"stdout": "\n".join(lines)}


def _accept(ctx):
    """手動改了某階段的檔案後，用 accept 重新認可並留下修改記錄；下游階段會標過期。"""
    args, flags = ctx["args"], ctx["flags"]
    d = args[0] if args else None
    stage = args[1] if len(args) > 1 else None
    note = flags["note"] if isinstance(flags.get("note"), str) else ""
    if not d or not stage or not note:
        raise StepError('用法：accept <set 資料夾> skeleton|plan|script|ai_review --note "改了什麼"', 2)
    d = Path(d).resolve()
    meta = load_meta(d)
    set_ = read_set(d)
    waiting = len(open_items(meta))
    accept_stage(meta, set_, stage, note, None, ctx["content"])
    save_meta(d, meta, set_)
    if stage == "ai_review":
        chain = {o["stage"]: o["state"] for o in check_chain(meta, set_, ctx["content"])}
        done = f"已放行這次的 AI 審稿結果，並關掉 {waiting} 條曾被擋的意見" if waiting else "已放行這次的 AI 審稿結果"
        return {"stdout": f"{done}，可以打包；重新審稿後要重新判斷",
                "stderr": [] if chain["ai_review"] == "ok" else [f"注意：AI 審稿已過期（上游改過），建議先重審再放行：python -m src run {d} --from ai_review --until ai_review --force --text claude"]}
    return {"stdout": f"已重新認可 {stage}，下游階段會標為過期，需要重跑"}


def _stamp(ctx):
    """給沒有 meta.json 的舊題組補登記。prompt 版本記為「未記錄」，因為當時用的版本已無從考證。"""
    args, flags = ctx["args"], ctx["flags"]
    d = Path(args[0]).resolve()
    model = flags["model"] if isinstance(flags.get("model"), str) else "unspecified"
    content = ctx["content"]
    set_ = read_set(d)
    meta = new_meta(d, set_["skeleton"])
    extra = {"model": model, "mode": "backfilled"}
    stamp(meta, set_, "skeleton")
    stamp(meta, set_, "paper")
    for st in ("plan", "script"):
        if set_.get(st):
            stamp(meta, set_, st, extra)
            meta["stages"][st]["prompt"] = None
    if set_.get("plan") and set_.get("script"):
        topic = next((t for t in content["topics"] if t["id"] == set_["skeleton"]["topic"]), None)
        r = validate(set_["skeleton"], set_["plan"], set_["script"], set_["paper"], topic, content["recipes"], content["profile"])
        stamp(meta, set_, "validate", {"ok": r["ok"], "block": sum(1 for i in r["issues"] if i["level"] == "block"), "warn": sum(1 for i in r["issues"] if i["level"] != "block")})
        if set_.get("check"):
            b = compare_blind(set_["plan"], set_["check"])
            stamp(meta, set_, "blind", {**extra, "warnings": len(b["issues"])})
            meta["stages"]["blind"]["prompt"] = None
    save_meta(d, meta, set_)
    return {"stdout": f"已補登記 {d}/meta.json"}


prompt = Step(name="prompt", kind="command", needs=[], produces=[], run=_prompt)
assemble = Step(name="assemble", kind="command", needs=[], produces=[], run=_assemble)
generate = Step(name="generate", kind="command", needs=[], produces=[], run=_generate)
preview = Step(name="preview", kind="command", needs=[], produces=[], run=_preview)
status = Step(name="status", kind="command", needs=[], produces=[], run=_status)
accept = Step(name="accept", kind="command", needs=[], produces=[], run=_accept)
def _cast(ctx):
    """給還沒選角的題組補選角（依題組的種子）；加 --recast 照目前的聲音名單重抽。補完要 accept skeleton，再從 plan 重跑。"""
    from .content import content_for, load_content
    from .core.cast import describe
    from .core.locale import cast_for_topic, fill_old_topic
    d = Path(ctx["args"][0]).resolve()
    skeleton = read_json(d / "skeleton.json")
    if skeleton.get("cast") and ctx["flags"].get("recast") is not True:
        raise StepError("這套題已經選過角；要照目前的聲音名單重抽，加 --recast", 2)
    topic = next((t for t in content_for(d, ctx["content"])["topics"] if t["id"] == skeleton["topic"]), None)
    if not topic:
        raise StepError(f"找不到主題 {skeleton['topic']}", 1)
    library = load_content()                               # 目前的題庫（ctx 的 content 已經換成題組自己的快照）
    current = next((t for t in [*library["topics"], *(t for s in library["sections"].values() for t in s["topics"])]
                    if t["id"] == skeleton["topic"]), None)
    topic = fill_old_topic(topic, current, skeleton)       # #284 以前的快照沒有國家、Host（#284）
    try:
        skeleton["cast"], skeleton["locale"] = cast_for_topic(skeleton, topic, ctx["content"]["voices"])
    except ValueError as e:
        raise StepError(str(e), 1)
    out = _cast_lines(skeleton["cast"], describe)          # 先算好輸出再寫檔：出錯時不留下半套寫入
    write_json(d / "skeleton.json", skeleton)
    return {"stdout": out}


def _cast_lines(c, describe):
    """選角的每個說話者一行（一人獨白只有 A），最後一行是誰拼字。"""
    roles = [r for r in c if r != "speller"]
    return "\n".join([f"{r}：{c[r]['id']}（{describe(c[r])}）" for r in roles] + [f"拼字：{c['speller'] or '無'}"])


cast = Step(name="cast", kind="command", needs=[], produces=[], run=_cast)


def _revoice(ctx):
    """只換錄音用的聲音：角色（口音、性別、年齡、誰拼字）不變，題目和對話都不用重寫。寫到 voice.json，之後重跑 speak。"""
    if "no-kokoro" in ctx["flags"]:                    # #373：只換用 Kokoro 的角色、只重錄那些片段，可一次給多套或考卷
        from .no_kokoro import run
        return run(ctx)
    if "role" in ctx["flags"]:                         # #327：只換一個角色，人挑聲音（工作室「角色聲音」）
        from .role_voice import run
        return run(ctx)
    from .core.cast import describe, revoice as pick
    if not ctx["args"]:
        raise StepError("用法：revoice <set 資料夾>　或　revoice <題組或完整考卷>… --no-kokoro [--dry-run]　或　revoice <題組> --role <A|B> [--to <聲音>]", 2)
    d = Path(ctx["args"][0]).resolve()
    skeleton = read_json(d / "skeleton.json")
    if not skeleton.get("cast"):
        raise StepError("這套題沒有選角；先跑 cast", 2)
    try:
        v = pick(skeleton, ctx["content"]["voices"])
    except ValueError as e:
        raise StepError(str(e), 1)
    out = _cast_lines(v, describe)
    write_json(d / "voice.json", v)
    return {"stdout": f"{out}\n接著重跑 speak"}


revoice = Step(name="revoice", kind="command", needs=[], produces=[], run=_revoice)


def _stats(ctx):
    """一套題組或一份完整考卷：每一步用了多少 token（見 core/usage.py）；給 sets 資料夾（或不給）：整體統計。--csv 一行一次呼叫。"""
    from .core.events import format_summary, summarize
    from .core.usage import exam_sets, format_exam, format_set, to_csv
    from .paths import sets_dir
    args, flags = list(ctx["args"]), ctx["flags"]
    if isinstance(flags.get("csv"), str):          # stats --csv <資料夾>
        args.append(flags["csv"])
    as_csv = "csv" in flags
    d = Path(args[0]).resolve() if args else sets_dir()
    if (d / "meta.json").exists():
        return {"stdout": to_csv([d]).rstrip("\n") if as_csv else format_set(d)}
    exam = exam_sets(d)
    if exam is not None:
        return {"stdout": to_csv([*(s for _, s in exam if (s / "meta.json").exists()), *([d] if (d / "events.jsonl").exists() else [])]).rstrip("\n")
                if as_csv else format_exam(d, exam)}
    if as_csv:
        return {"stdout": to_csv([p.parent for p in sorted(Path(d).glob("*/meta.json"))]).rstrip("\n")}
    return {"stdout": format_summary(summarize(d))}


def _snapshot(ctx):
    """給舊題組補快照：只有「目前題庫」的指紋與抽題當時登記的相同時才補（不然快照就不是當時用的內容）。"""
    from .content import SNAPSHOT, snapshot_of
    from .core.artifact import make_artifact_info
    if not ctx["args"]:
        raise StepError("用法：snapshot <set 資料夾> [--refresh-topic]", 2)
    d = Path(ctx["args"][0]).resolve()
    if not has_meta(d):
        raise StepError("沒有 meta.json", 2)
    if ctx["flags"].get("refresh-topic") is True:
        return _refresh_topic(d)
    if (d / SNAPSHOT).exists():
        return {"stdout": f"{d.name} 已經有 {SNAPSHOT}"}
    meta, set_, content = load_meta(d), read_set(d), ctx["content"]
    topic = next((t for t in content["topics"] if t["id"] == set_["skeleton"]["topic"]), None)
    now = make_artifact_info(topic, content["recipes"], content["profile"])["inputs"]
    changed = [k for k in now if (meta.get("inputs") or {}).get(k) != now[k]]
    if changed:
        raise StepError(f"目前題庫的 {'、'.join(changed)} 已和抽題當時不同，補快照會記錄錯的內容；這套題請重抽，或用 accept skeleton 認可目前題庫", 1)
    (d / SNAPSHOT).write_text(dumps(snapshot_of(topic, content["recipes"], content["profile"])) + "\n", encoding="utf-8")
    return {"stdout": f"已補 {d / SNAPSHOT}"}


def _refresh_topic(d):
    """snapshot --refresh-topic（#317）：把快照的主題換成目前主題檔，配方、設定和其他檔案都不動。
    寫完 status 會顯示骨架「輸入已改：topic」，接著 accept skeleton 認可；要重做哪幾步看 topic-usage 印的指令。"""
    from .content import SNAPSHOT, load_content
    from .topic_usage import all_topics
    f = d / SNAPSHOT
    if not f.exists():
        raise StepError(f"{d.name} 沒有 {SNAPSHOT}（舊題組跟著題庫走，不用同步）", 2)
    snap = read_json(f)
    topic_id = read_json(d / "skeleton.json")["topic"]
    current = next((t for t in all_topics(load_content()) if t["id"] == topic_id), None)   # 目前的題庫（ctx 的 content 已經換成題組自己的快照）
    if not current:
        raise StepError(f"主題檔沒有 {topic_id}，不能同步（主題已刪，要換主題重組）", 1)
    if snap["topic"] == current:
        return {"stdout": f"{d.name} 的快照已經是目前的主題檔，不用同步"}
    f.write_text(dumps({**snap, "topic": current}) + "\n", encoding="utf-8")
    return {"stdout": f"已把 {f} 的主題換成目前的主題檔；接著 accept <set> skeleton --note …，再照 topic-usage 印的指令重做"}


def _report(ctx):
    """產出審稿報告 review-report.md（程式示警＋AI 審稿結果），並印出來。"""
    from .core.report import to_markdown, write_report
    if not ctx["args"]:
        raise StepError("用法：report <set 資料夾>", 2)
    d = Path(ctx["args"][0]).resolve()
    r = write_report(d, ctx["content"])
    if not r:
        raise StepError("沒有 meta.json", 2)
    return {"stdout": to_markdown(r) + f"\n已寫入 {d / 'review-report.md'}"}


report = Step(name="report", kind="command", needs=[], produces=["review-report.md"], run=_report)
snapshot = Step(name="snapshot", kind="command", needs=[], produces=["content.json"], run=_snapshot)


def _doctor(ctx):
    from .content import load_content
    from .doctor import FAIL, checks, format_rows
    from .paths import sets_dir
    rows = checks(load_content, sets_dir())
    return {"stdout": format_rows(rows), "exit_code": 1 if any(r[0] == FAIL for r in rows) else 0}


doctor = Step(name="doctor", kind="command", needs=[], produces=[], run=_doctor)
stats = Step(name="stats", kind="command", needs=[], produces=[], run=_stats)
stamp_cmd = Step(name="stamp", kind="command", needs=[], produces=[], run=_stamp)
