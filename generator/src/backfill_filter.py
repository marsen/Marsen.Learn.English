"""回填：把 AI 意見篩選（review_filter，#278）套用到已經打包好的完整考卷，不重審、不重錄。

  uv run python -m src.backfill_filter <考卷資料夾或 set.json>… --out <資料夾> [--text claude] [--model 名稱]

- 來源只讀：<考卷>/set.json 和 audio.mp3。意見取自成品裡各段的 provenance.ai_review.findings（不是題組資料夾的 ai_review.json，那邊可能比成品新）
- 每份考卷一次 AI 呼叫：四段的題目卷、逐字稿、答案、計分規則和所有 info 級意見一起送（提示詞和出題流程的 review_filter 是同一個 builder）；
  沒有 info 級意見就不呼叫。warn／block 一律保留
- 程式示警（provenance.warnings）只留 AI 沒有裁決為誤報（ai_ruling 不是 "ok"）的，和打包（bundle）一樣
- 輸出 <out>/<考卷編號>/：set.json、audio.mp3（原檔複製）、review_filter.json（每則留／刪和理由、被拿掉的示警、用量）
- 篩選呼叫失敗或回覆格式不對：該份的 AI 意見全部保留，記在 review_filter.json 的 error，不默默刪意見
- 寫檔前自檢，有一項不過就不寫、結束碼 1：讀回再寫出和原檔逐位元相同；拿掉 findings／warnings 後其他內容逐位元相同；
  留下的是原本的子序列；錄音的 sha256 和原檔、set.json 記載的相同
- --out 在任何一個 git repo（這支程式的、來源的）底下就拒絕：輸出只放 repo 外面（例如 scratchpad）
- 已經有回覆（<out>/<編號>/responses/review_filter.json）而且提示詞沒變就沿用，不再呼叫；提示詞變了舊回覆改名留著
"""
import copy
import hashlib
import shutil
import sys
from pathlib import Path

from .core.jsonio import dumps, loads
from .errors import AssembleError, ProviderError
from .providers.text import get_text_provider
from .steps.review_filter import KIND, build_filter_prompt, filter_items, kept, sent_to_ai

HERE = Path(__file__).resolve().parent


def repo_of(path):
    """path 所在的 git repo 根目錄（往上找 .git，檔案或資料夾都算）；不在 repo 裡回傳 None。"""
    p = Path(path).resolve()
    for c in [p, *p.parents]:
        if (c / ".git").exists():
            return c
    return None


def refuse_out(out, sources):
    """--out 在這支程式或任何來源所在的 repo 底下就回傳原因，否則 None。"""
    out = Path(out).resolve()
    for r in {repo_of(HERE), *(repo_of(s) for s in sources)} - {None}:
        if out == r or r in out.parents:
            return f"--out {out} 在 git repo {r} 底下：輸出只能放在 repo 外面"
    return None


def _findings(section):
    return list((section["provenance"].get("ai_review") or {}).get("findings") or [])


def _strip(exam):
    """拿掉 AI 意見和程式示警，剩下的部分（自檢用）。"""
    e = copy.deepcopy(exam)
    for s in e["sections"]:
        p = s["provenance"]
        if p.get("ai_review"):
            p["ai_review"].pop("findings", None)
        p.pop("warnings", None)
    return e


def is_subsequence(small, big):
    it = iter(big)
    return all(any(x == y for y in it) for x in small)


def self_check(raw, exam, new, audio_src, audio_out):
    """回傳問題清單（空的就是通過）。raw 是原檔的位元組。"""
    problems = []
    if (dumps(exam) + "\n").encode("utf-8") != raw:
        problems.append("原檔讀回再寫出不是逐位元相同，無法保證只改 AI 意見")
    if dumps(_strip(exam)) != dumps(_strip(new)):
        problems.append("拿掉 AI 意見和示警後，內容和原檔不同")
    for a, b in zip(exam["sections"], new["sections"]):
        if not is_subsequence(_findings(b), _findings(a)):
            problems.append(f"Section {a['ielts_section']} 的 AI 意見不是原本的子序列")
        if not is_subsequence(b["provenance"].get("warnings") or [], a["provenance"].get("warnings") or []):
            problems.append(f"Section {a['ielts_section']} 的示警不是原本的子序列")
    sha = [hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in (audio_src, audio_out)]
    if sha[0] != sha[1] or sha[0] != exam["audio"]["sha256"]:
        problems.append("錄音的 sha256 和原檔或 set.json 記載的不同")
    return problems


def build_prompt(exam):
    """整份考卷一個提示詞；回傳 (提示詞或 None, 攤平的意見)。沒有 info 級意見回傳 None。"""
    flat, notes = [], []
    for s in exam["sections"]:
        for f in _findings(s):
            flat.append(f)
            if f.get("severity") == "info":
                notes.append({**f, "section": s["ielts_section"]})
    if not sent_to_ai(flat):
        return None, flat
    sections = [{"section": s["ielts_section"], "paper": s["paper"], "turns": s["transcript"]["turns"], "answers": s["answers"]["answers"]}
                for s in exam["sections"]]
    return build_filter_prompt(sections, notes), flat


def _reuse_or_archive(work, prompt):
    """提示詞和上次一樣就沿用舊回覆；不一樣就把舊回覆改名（不刪），重新問。"""
    pf, rf = work / "prompts" / f"{KIND}.md", work / "responses" / f"{KIND}.json"
    if rf.exists() and (not pf.exists() or pf.read_text(encoding="utf-8") != prompt):
        n = 1
        while (bak := rf.with_name(f"{KIND}.old{n}.json")).exists():
            n += 1
        rf.rename(bak)
    pf.parent.mkdir(parents=True, exist_ok=True)
    pf.write_text(prompt, encoding="utf-8")


def filter_exam(src, out_root, provider, out=print):
    """一份考卷。回傳紀錄 dict（含 ok、calls、cost_usd）。"""
    src = Path(src)
    src = src / "set.json" if src.is_dir() else src
    raw = src.read_bytes()
    exam = loads(raw.decode("utf-8"))
    work = Path(out_root) / exam["set_id"]
    work.mkdir(parents=True, exist_ok=True)
    prompt, flat = build_prompt(exam)
    record = {"set_id": exam["set_id"], "title": exam.get("title"), "source": str(src), "source_sha256": hashlib.sha256(raw).hexdigest(),
              "status": "no_info", "error": None, "calls": 0, "cost_usd": None, "model": None}
    items = filter_items(flat, None) if prompt is None else None
    if prompt is not None:
        _reuse_or_archive(work, prompt)
        try:
            r = provider["generate"](KIND, prompt, work)
            usage = (r.get("event") or {}).get("usage")
            record["calls"] = 0 if (r.get("event") or {}).get("reused") else 1
            record["cost_usd"] = (usage or {}).get("cost_usd")
            record["model"] = (usage or {}).get("model") or r.get("model")
            if r["status"] != "done":
                raise ProviderError(f"還沒有回覆（{provider['name']} 模式）：{r.get('instructions', '')}")
            items = filter_items(flat, r["data"])
            record["status"] = "ok"
        except (ProviderError, AssembleError) as e:       # 失敗：全部保留，不默默刪意見
            ev = getattr(e, "event", None) or {}
            if ev.get("usage"):
                record["calls"], record["cost_usd"] = 1, ev["usage"].get("cost_usd")
            record["status"], record["error"] = "failed", str(e)
            items = None
    new = copy.deepcopy(exam)
    pos, out_items, dropped_warnings = 0, [], []
    for s_old, s_new in zip(exam["sections"], new["sections"]):
        fs = _findings(s_old)
        mine = items[pos: pos + len(fs)] if items is not None else None
        pos += len(fs)
        if s_new["provenance"].get("ai_review") and mine is not None:
            s_new["provenance"]["ai_review"]["findings"] = kept(fs, mine)
        out_items += [{"section": s_old["ielts_section"], "source_set_id": s_old.get("source_set_id"), **x} for x in (mine or [])]
        ws = s_old["provenance"].get("warnings")
        if ws is not None:
            s_new["provenance"]["warnings"] = [w for w in ws if w.get("ai_ruling") != "ok"]
            dropped_warnings += [{"section": s_old["ielts_section"], **w} for w in ws if w.get("ai_ruling") == "ok"]
    audio_src = src.parent / exam["audio"]["file"]
    tmp = work / "set.json.tmp"
    tmp.write_text(dumps(new) + "\n", encoding="utf-8")
    shutil.copyfile(audio_src, work / "audio.mp3")
    problems = self_check(raw, exam, new, audio_src, work / "audio.mp3")
    record.update(items=out_items, dropped_warnings=dropped_warnings, problems=problems, ok=not problems,
                  counts={"findings": [len(flat), sum(len(_findings(s)) for s in new["sections"])],
                          "warnings": [sum(len(s["provenance"].get("warnings") or []) for s in exam["sections"]),
                                       sum(len(s["provenance"].get("warnings") or []) for s in new["sections"])]})
    if problems:
        tmp.unlink()
        (work / "audio.mp3").unlink()
    else:
        tmp.replace(work / "set.json")
    (work / "review_filter.json").write_text(dumps(record) + "\n", encoding="utf-8")
    c = record["counts"]
    out(f"{exam['set_id']} {exam.get('title')}：AI 意見 {c['findings'][0]} → {c['findings'][1]}，示警 {c['warnings'][0]} → {c['warnings'][1]}"
        f"（{record['status']}{'，' + record['error'] if record['error'] else ''}）" + "".join(f"\n  自檢沒過：{p}" for p in problems))
    return record


def main(argv=None, provider=None, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = {}
    for k in ("--out", "--text", "--model"):
        if k in argv:
            i = argv.index(k)
            opts[k] = argv[i + 1] if i + 1 < len(argv) else None
            del argv[i: i + 2]
    if not argv or not opts.get("--out"):
        out("用法：python -m src.backfill_filter <考卷資料夾或 set.json>… --out <資料夾> [--text claude] [--model 名稱]")
        return 2
    why = refuse_out(opts["--out"], argv)
    if why:
        out(why)
        return 2
    provider = provider or get_text_provider(opts.get("--text") or "claude", model=opts.get("--model"))
    records = [filter_exam(a, opts["--out"], provider, out) for a in argv]
    calls, cost = sum(r["calls"] for r in records), sum(r["cost_usd"] or 0 for r in records)
    out(f"共 {len(records)} 份，呼叫 AI {calls} 次，約 ${cost:.2f}；失敗 {sum(r['status'] == 'failed' for r in records)} 份、自檢沒過 {sum(not r['ok'] for r in records)} 份")
    return 0 if all(r["ok"] for r in records) else 1


if __name__ == "__main__":
    sys.exit(main())
