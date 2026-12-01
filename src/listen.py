"""指令 listen（#307）：聽錄音作答，確認錄音念得對、聽得清楚。題組、完整考卷都能跑。

  1. 轉文字：audio/full.mp3 照 audio/timing.json 一輪一輪用 Whisper（和錄音檢查同一個模型）轉回文字 → listen/heard.json
     錄音沒變（mp3 的 sha1 一樣）就沿用，不重轉
  2. AI 作答：只給題目卷和聽到的文字（不給逐字稿、答案、evidence）。題組問一次，完整考卷一段問一次
     prompt 沒變就沿用上次的回覆（不再花 token）；--asr-only 不問 AI
  3. 比對（src/core/listen.py）→ listen/result.json，重畫預覽頁

不改題組的任何其他檔案：不登記 meta.json、不進 set.json、不動 plan／script／錄音。完整考卷的結果和用量寫在考卷工作資料夾，各段題組資料夾只讀。
用量（token）記在 events.jsonl（題組的，或考卷工作資料夾的），stats 算得到（#295）。"""
import hashlib
import time
from pathlib import Path

from .content import content_for, load_content
from .core.answer import full_key, read_fixes
from .core.events import log_event, usage_event
from .core.jsonio import dumps, read_json
from .core.listen import describe, find_mismatches, section_heard, unclear_of, wrong_answers
from .core.preview import render_exam_preview
from .core.usage import exam_sets
from .errors import ProviderError, StepError
from .paths import out_dir
from .providers.speech import get_speech_provider
from .providers.text import get_text_provider
from .steps.base import Step
from .steps.listen import KIND, build_listen_prompt

LISTEN_DIR = "listen"
PENDING = 3


def sha1_of(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def listen_result(d):
    """預覽頁用：資料夾裡的聽錄音作答結果，加上 stale（錄音換過了，結果是舊的）。沒有結果回傳 None。"""
    f, mp3 = Path(d) / LISTEN_DIR / "result.json", Path(d) / "audio" / "full.mp3"
    if not f.exists():
        return None
    r = read_json(f)
    return {**r, "stale": not mp3.exists() or r.get("audio_sha1") != sha1_of(mp3)}


def _sections(d):
    """要聽的每一段：[{section, set_dir, prefix, work, first_question}]。題組只有一段（沒有前綴）。"""
    d = Path(d)
    if (d / "meta.json").exists():
        return False, [{"section": None, "set_dir": d, "prefix": "", "work": d / LISTEN_DIR, "first_question": 1}]
    sets = exam_sets(d) if (d / "exam.json").exists() else None
    if not sets:
        raise StepError(f"{d} 不是題組（沒有 meta.json），也不是完整考卷的工作資料夾（沒有 exam.json）", 2)
    first = {s.get("section"): s.get("first_question", 1) for s in read_json(d / "exam.json").get("sections", [])}
    return True, [{"section": n, "set_dir": sd, "prefix": f"s{n}-", "work": d / LISTEN_DIR / f"s{n}", "first_question": first.get(n, 1)}
                  for n, sd in sets]


def _heard(d, flags, out, transcribe):
    mp3, timing, f = d / "audio" / "full.mp3", d / "audio" / "timing.json", d / LISTEN_DIR / "heard.json"
    if not mp3.exists() or not timing.exists():
        raise StepError(f"{d} 還沒有錄音（audio/full.mp3、audio/timing.json），先錄音再聽", 1)
    if f.exists() and not flags.get("force") and read_json(f).get("audio_sha1") == sha1_of(mp3):
        out("錄音沒變，沿用上次轉的文字（listen/heard.json）")
        return read_json(f)
    out("用 Whisper 把錄音一輪一輪轉回文字…")
    try:
        transcribe(mp3, timing, f)
    except RuntimeError as e:
        raise StepError(str(e), 1)
    return read_json(f)


def _ask(sec, prompt, flags, log_dir, is_exam, provider):
    """問 AI（或沿用上次的回覆）。prompt 和上次不同、或加了 --force，就丟掉舊回覆重問。回傳 (狀態, 回覆或說明)。"""
    work = sec["work"]
    saved, response = work / "prompts" / f"{KIND}.md", work / "responses" / f"{KIND}.json"
    if response.exists() and (flags.get("force") or not saved.exists() or saved.read_text(encoding="utf-8") != prompt):
        response.unlink()
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(prompt, encoding="utf-8")
    who = {"kind": KIND, "mode": provider["name"], "model": flags.get("model") if isinstance(flags.get("model"), str) else None}
    if is_exam:
        who["section"] = sec["section"]
    t0 = time.time()
    try:
        r = provider["generate"](KIND, prompt, work)
    except ProviderError as e:
        log_event(log_dir, "generate", 1, time.time() - t0, need_meta=not is_exam, **who, **(usage_event(KIND, log_dir, e.event) if e.event else {}))
        raise StepError(str(e), 1)
    log_event(log_dir, "generate", 0 if r.get("status") == "done" else PENDING, time.time() - t0, need_meta=not is_exam,
                  **who, **usage_event(KIND, log_dir, r.get("event")))
    if r.get("status") == "pending":
        return "pending", r.get("instructions", "")
    return "done", r["data"] if isinstance(r.get("data"), dict) else {}


def _sort_key(f):
    return (0 if f["level"] == "warn" else 1, f.get("question_number", 0), f["check"])


def listen(d, flags, out=print, transcribe=None, provider=None):
    """跑一次聽錄音作答。transcribe(mp3, timing, out_json)、provider（文字提供者）可以換成假的（測試用）。回傳 (結束碼, 結果或 None)。"""
    d = Path(d).resolve()
    is_exam, sections = _sections(d)
    transcribe = transcribe or get_speech_provider("mixed")["transcribe"]
    heard = _heard(d, flags, out, transcribe)
    asr_only = flags.get("asr-only") is True
    if not asr_only and provider is None:
        provider = get_text_provider(flags["text"] if isinstance(flags.get("text"), str) else "manual", model=flags.get("model"))
    findings, unclear, pending, asked = [], [], [], 0
    for sec in sections:
        sd = sec["set_dir"]
        if not (sd / "plan.json").exists():
            raise StepError(f"找不到題組資料夾 {sd}（或裡面沒有 plan.json）", 1)
        paper, script = read_json(sd / "paper.json"), read_json(sd / "script.json")
        plan = full_key(read_json(sd / "plan.json"), paper, read_fixes(sd), articles=False)
        heard_of = section_heard(heard["turns"], sec["section"] if is_exam else None)
        evidence = {e["question_id"]: e for e in script.get("evidence", [])}
        found = find_mismatches(plan, script, heard_of)
        if not asr_only:
            turns = [{"id": t["id"], "speaker": heard_of[t["id"]]["speaker"], "heard": heard_of[t["id"]]["heard"]} for t in script["turns"] if t["id"] in heard_of]
            status, reply = _ask(sec, build_listen_prompt(paper, turns), flags, d, is_exam, provider)
            if status == "pending":
                pending.append(reply)
                continue
            asked += 1
            found = wrong_answers(plan, reply) + found
            unclear += [dict(u, section=sec["section"]) if is_exam else u for u in unclear_of(reply, heard_of, sec["prefix"])]
        order = {a["question_id"]: n for n, a in enumerate(plan["answers"])}
        for f in describe(found, script, heard_of, evidence, sec["prefix"]):
            n = sec["first_question"] + order.get(f["question_id"], 0)
            findings.append({**f, "question_number": n, **({"section": sec["section"]} if is_exam else {})})
    if pending:
        out("\n".join(pending))
        return PENDING, None
    findings.sort(key=_sort_key)
    result = {"audio_sha1": heard["audio_sha1"], "model": heard.get("model"), "asr_only": asr_only, "sections": [s["section"] for s in sections] if is_exam else None,
              "questions": sum(len(read_json(s["set_dir"] / "plan.json")["answers"]) for s in sections),
              "wrong": [f for f in findings if f["check"].startswith("L")], "mismatch": [f for f in findings if f["check"].startswith("C")], "unclear": unclear}
    (d / LISTEN_DIR).mkdir(exist_ok=True)
    (d / LISTEN_DIR / "result.json").write_text(dumps(result) + "\n", encoding="utf-8")
    return 0, result


def summary(result):
    warn = sum(f["level"] == "warn" for f in result["wrong"] + result["mismatch"])
    info = sum(f["level"] == "info" for f in result["wrong"] + result["mismatch"])
    wrong = len({(f.get("section"), f["question_id"]) for f in result["wrong"] if f["check"] == "L1"})
    head = "只轉文字、比對答案句（沒有問 AI）" if result["asr_only"] else f"聽錄音作答：{result['questions']} 題答錯 {wrong} 題"
    return f"{head}；warn {warn} 項、info {info} 項；AI 覺得聽不懂的地方 {len(result['unclear'])} 處"


def format_findings(result):
    lines = []
    for f in result["wrong"] + result["mismatch"]:
        lines.append(f"{f['level']:4} {f['check']} 第 {f['question_number']} 題  {f['why']}")
        for x in f["lines"]:
            lines.append(f"       {x['turn']} {x['at']}  稿：{x['transcript'][:70]}")
            lines.append(f"       {' ' * len(x['turn'])} {' ' * len(x['at'])}  聽：{x['heard'][:70]}")
    for u in result["unclear"]:
        lines.append(f"聽不懂 {u['turn']} {u.get('at', '')}  {u['what']}")
    return "\n".join(lines)


def _rerender_preview(d, is_exam, content, out):
    if not is_exam:
        from .commands import preview
        preview.run({"args": [str(d)], "flags": {}, "content": content_for(d, content)})
        return d / "preview.html"
    made = out_dir() / "exams" / d.name / "set.json"
    if not made.exists():
        out(f"預覽頁沒有更新：找不到完整考卷的成品 {made}")
        return None
    page = d / "preview.html"
    page.write_text(render_exam_preview(read_json(made), audio="audio/full.mp3", listen=listen_result(d)), encoding="utf-8")
    return page


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if not args:
        raise StepError("用法：listen <題組或完整考卷資料夾> [--text claude|manual] [--asr-only] [--force]", 2)
    d = Path(args[0]).resolve()
    msgs = []
    code, result = listen(d, flags, out=lambda m: print(m, flush=True))
    if result is None:
        return {"exit_code": code}
    content = ctx.get("content") or load_content()
    page = _rerender_preview(d, (d / "exam.json").exists() and not (d / "meta.json").exists(), content, msgs.append)
    text = "\n".join([summary(result), format_findings(result), *msgs, f"結果：{d / LISTEN_DIR / 'result.json'}", *([f"預覽頁：{page}"] if page else [])])
    return {"stdout": text, "exit_code": code}


listen_cmd = Step(name="listen", kind="command", needs=[], produces=["listen/heard.json", "listen/result.json"], run=_run)
