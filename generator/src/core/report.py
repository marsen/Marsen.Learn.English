"""審稿報告：把「程式的示警」與「AI 審稿的發現」放在同一份，給人看，也給 AI 放行用。

報告只讀檔案現算（不另存狀態）：
  warnings  程式找到的示警（驗證規則 warn 級、盲答比對 B1–B3），每條有固定編號 w01、w02…
  ai        AI 審稿的結果（ai_review.json）：逐條裁決示警、另外發現的問題
  verdict   由「程式」判定，不採信 AI 自己說的：
              pass          AI 審稿是最新的，每條示警都裁決為沒問題，且沒有 warn／block 級的發現
              needs_human   其他情況（有未裁決或有問題的示警、有發現、驗證沒過…），有疑慮，下游要留意
              not_run       還沒做 AI 審稿，或 AI 審稿已過期
  gate      會擋下打包的意見＝這次審稿擋的（答案不唯一、對話前後矛盾；審稿無效時沒有；整條照規則不收的 declined 不算）＋ pending。
            人工放行（accept ai_review）後是空的
  pending   曾被擋、還沒有人放行，而且這次擋的裡面沒有同一條（題號、類別、內容都一樣）的舊意見（#309）：
            這次沒報、降級、改類別、審稿過期都算，換句話再報的也算（label 是「這次還是擋」）
  blocked   曾被擋的意見全部（meta.json 的 review_blocked，含已放行的），每筆多了 label（這次審稿的狀態）和 changed（內容改過沒有）
  filter    篩選 AI 意見的結果（review_filter.json，#278）：{state, items}；不影響 verdict 和 gate（兩者看篩選前的全部意見）
  review_redo  審稿擋下後的自動處理紀錄（events.jsonl 的 review_redo，#302）：重抽、重寫、到上限停下，每條意見判在哪一邊
"""
from pathlib import Path

from . import blocked
from .artifact import hash_of
from .events import REVIEW_REDO, read_events
from .jsonio import read_json
from .meta import check_chain, has_meta, load_meta, read_set

SEVERITIES = ("info", "warn", "block")
RULINGS = ("ok", "problem")
GATE_CATEGORIES = ("ambiguity", "consistency")
FIX_LABEL = {"answers": "答案清單", "transcript": "對話", "questions": "選項／題目卷", "declined": "照規則不收", "unsure": "拿不準能不能收"}
REDO_LABEL = {"plan": "退回 plan 重抽", "script": "重寫對話", "stop": "到上限，停下來等人", "declined": "照規則不收", "unsure": "拿不準能不能收，等人確認"}


def collect_warnings(d, content):
    """程式找到的示警，依固定順序編號。回傳 list of {id, source, rule, level, question_id, message, message_en}。
    message 是中文（審稿報告、命令列）；message_en 是英文（打包進 set.json、給 AI 審稿），沒有英文時跟 message 一樣。"""
    from ..steps.blind_compare import compare_blind          # 延後載入：steps 套件會反過來用到這裡
    from ..steps.validate import validate
    d = Path(d)
    s = read_set(d)
    items = []
    if all(s.get(k) for k in ("skeleton", "plan", "script", "paper")):
        topic = next((t for t in content["topics"] if t["id"] == s["skeleton"]["topic"]), None)
        r = validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])
        items += [("validate", i) for i in r["issues"] if i["level"] != "block"]
    if s.get("plan") and s.get("check"):
        items += [("blind", i) for i in compare_blind(s["plan"], s["check"])["issues"]]
    return [{"id": f"w{n:02d}", "source": src, "rule": i["rule"], "level": i["level"], "question_id": i.get("question_id"),
             "message": i["message"], "message_en": i.get("message_en") or i["message"]}
            for n, (src, i) in enumerate(items, 1)]


def judge(ai, warnings, chain_state):
    """放行判定。回傳 (verdict, reasons)。ai 是 ai_review.json 的內容或 None；chain_state 是 {階段: 狀態}。"""
    if chain_state.get("validate") != "ok":
        return "needs_human", [f"驗證不是最新且通過（{chain_state.get('validate')}）"]
    st = chain_state.get("ai_review")
    if ai is None or st in (None, "missing"):
        return "not_run", ["還沒有做 AI 審稿"]
    if st != "ok":
        return "not_run", ["AI 審稿已過期（上游改過），要重做"]
    reasons = []
    rulings = {r.get("id"): r for r in ai.get("warning_resolutions", [])}
    for w in warnings:
        r = rulings.get(w["id"])
        if not r:
            reasons.append(f"示警 {w['id']} 沒有被逐條裁決：{w['message']}")
        elif r.get("ruling") != "ok":
            reasons.append(f"示警 {w['id']}，AI 認為是真的問題：{r.get('reason', '')}")
        elif not str(r.get("reason", "")).strip():
            reasons.append(f"示警 {w['id']} 裁決沒有附理由")
    for f in ai.get("findings", []):
        if f.get("severity") in ("warn", "block"):
            where = f"{f['question_id']} " if f.get("question_id") else ""
            reasons.append(f"AI 發現（{f['severity']}）{where}：{f.get('message', '')}")
    return ("pass" if not reasons else "needs_human"), reasons


def gate_findings(ai, declined=()):
    """會擋下打包的 AI 發現：答案不唯一、對話前後矛盾，等級 warn 以上。其他類別只提醒。
    declined：這次審稿照規則不收的寫法（meta 的 ai_review.declined）；整條意見都不收的才不算，混著別的寫法的照擋。"""
    ruled = [x for x in declined if x.get("whole")]
    return [f for f in (ai or {}).get("findings", []) if f.get("category") in GATE_CATEGORIES and f.get("severity") in ("warn", "block")
            and not any(blocked.same(x, f) for x in ruled)]


def gate_line(f):
    if f.get("label"):                                       # 曾被擋的意見：多寫當初的等級和這次審稿的狀態（#309）
        return f"[{f.get('category')}／{f.get('severity')}] {f.get('question_id') or '整段'}　{f.get('message', '')}　→ {f['label']}"
    where = f"{f['question_id']} " if f.get("question_id") else ""
    return f"[{f.get('category')}] {where}{f.get('message', '')}"


def build_report(d, content):
    d = Path(d)
    if not has_meta(d):
        return None
    meta = load_meta(d)
    set_ = read_set(d)
    chain = check_chain(meta, set_, content)
    state = {o["stage"]: o["state"] for o in chain}
    warnings = collect_warnings(d, content)
    ai_file = d / "ai_review.json"
    ai = read_json(ai_file) if ai_file.exists() else None
    verdict, reasons = judge(ai, warnings, state)
    record = (meta.get("stages") or {}).get("ai_review") or {}
    gate = [] if verdict == "not_run" or record.get("released") else gate_findings(ai, record.get("declined") or ())
    past = _blocked_items(meta, set_, ai, record, state.get("ai_review") == "ok")
    pending = [x for x in past if not x.get("released") and not any(blocked.same(x, f) for f in gate)]
    gate = gate + pending
    if pending:
        verdict = "needs_human" if verdict == "pass" else verdict
        reasons = [*reasons, f"曾被擋的意見還有 {len(pending)} 條等人確認"]
    fix_file = d / "answer_fix.json"
    fixes = read_json(fix_file) if fix_file.exists() else None
    redo = [e for e in read_events(d) if e.get("step") == REVIEW_REDO]
    answers = {a["question_id"]: a["answer"] for a in (set_["plan"] or {}).get("answers") or []}
    filt_file = d / "review_filter.json"
    filt = {"state": state.get("review_filter"), "items": read_json(filt_file)["items"] if filt_file.exists() else None}
    return {"set_id": meta["set_id"], "filter": filt, "answer_fix": fixes, "review_redo": redo, "declined": [{**x, "answer": answers.get(x["question_id"])} for x in record.get("declined") or []], "verdict": verdict, "reasons": reasons, "gate": gate, "pending": pending, "blocked": past, "warnings": warnings, "ai": ai,
            "ai_meta": {k: record.get(k) for k in ("model", "mode", "at")} if record else None, "chain": {o["stage"]: o["state"] for o in chain}}


def _blocked_items(meta, set_, ai, record, fresh):
    """曾被擋的意見，每筆加上這次審稿的狀態（label）和擋下後內容改過沒有（changed）。"""
    items = meta.get(blocked.KEY) or []
    if not items:
        return []
    now, review = blocked.basis_of(set_), hash_of(ai) if ai else None
    findings, stops = (ai or {}).get("findings", []), gate_findings(ai, record.get("declined") or ())
    return [{**x, "label": blocked.label(x, findings, stops, review, fresh), "changed": blocked.changed_since(x, now)} for x in items]


VERDICT_LABEL = {"pass": "通過", "needs_human": "有疑慮", "not_run": "還沒有有效的 AI 審稿"}


def to_markdown(r):
    lines = [f"# 審稿報告：{r['set_id']}", "", f"**結論：{VERDICT_LABEL[r['verdict']]}**", ""]
    if r["gate"]:
        lines += ["## 不能打包", *[f"- {gate_line(f)}" for f in r["gate"]], ""]
    if r.get("declined"):
        lines += ["## 照規則不收（不用處理）",
                  *[f"- {x['question_id']}（標準答案 {x['answer']}）：{'、'.join(x['forms']) or x['message']}　→ {x['why']}" + (f"（AI 拿不準：{x['note']}）" if x.get("note") else "") for x in r["declined"]], ""]
    if r["reasons"]:
        lines += ["## 疑慮的原因", *[f"- {x}" for x in r["reasons"]], ""]
    if r.get("blocked"):
        lines += ["## 曾被擋的意見", *[_blocked_line(x) for x in r["blocked"]], ""]
    rulings = {x.get("id"): x for x in (r["ai"] or {}).get("warning_resolutions", [])}
    lines += [f"## 程式示警（{len(r['warnings'])} 條）"]
    if not r["warnings"]:
        lines += ["（沒有）"]
    for w in r["warnings"]:
        q = f" {w['question_id']}" if w.get("question_id") else ""
        ru = rulings.get(w["id"])
        verdict = f"　→ AI 裁決：{'沒問題' if ru['ruling'] == 'ok' else '有問題'}，{ru.get('reason', '')}" if ru else "　→ AI 還沒裁決"
        lines.append(f"- **{w['id']}** [{w['source']} {w['rule']}]{q}　{w['message']}{verdict}")
    lines += ["", "## AI 發現"]
    findings = (r["ai"] or {}).get("findings", [])
    if not findings:
        lines += ["（沒有）" if r["ai"] else "（AI 審稿還沒做）"]
    for f in findings:
        q = f" {f['question_id']}" if f.get("question_id") else ""
        lines.append(f"- [{f.get('severity')}] {f.get('category', '')}{q}：{f.get('message', '')}" + (f"　建議：{f['suggestion']}" if f.get("suggestion") else ""))
    lines += _filter_lines(r)
    if r.get("answer_fix"):
        lines += ["", "## AI 補上的可接受答案"]
        lines += [f"- {x['question_id']}：{'、'.join(x['accepted'])}" for x in r["answer_fix"]["added"]] or ["（沒有）"]
        lines += ["", "## 問題在哪一邊"]
        lines += [f"- {x.get('question_id') or '整段對話'}：{FIX_LABEL[x['fix_in']]}" for x in r["answer_fix"].get("findings") or []]
    if r.get("review_redo"):
        lines += ["", "## AI 審稿擋下後的處理"]
        for e in r["review_redo"]:
            lines.append(f"- {e.get('at', '')} {REDO_LABEL.get(e.get('redo'), e.get('redo'))}")
            lines += [f"  - {x.get('question_id') or '整份'}：{FIX_LABEL.get(x.get('fix_in'), '沒有判斷')}" + (f"（{x['reason']}）" if x.get("reason") else "")
                      for x in e.get("findings") or []]
    if r["ai"] and r["ai"].get("summary"):
        lines += ["", "## AI 摘要", r["ai"]["summary"]]
    if r.get("ai_meta"):
        lines += ["", f"（AI 審稿：{r['ai_meta'].get('mode')} / {r['ai_meta'].get('model')} / {r['ai_meta'].get('at')}）"]
    return "\n".join(lines) + "\n"


def _blocked_line(x):
    done = x.get("released")
    state = f"已放行（{done['at']}）：{done['note']}" if done else "待人確認"
    return f"- {gate_line(x)}\n  - {state}　（{x['at']} 擋下；{x['changed']}）"


def _filter_lines(r):
    """篩選 AI 意見（#278）：老師看得到幾則；篩掉的逐則列出理由（只留在本機，不打包）。"""
    f = r.get("filter") or {}
    if not r["ai"] or not (r["ai"].get("findings")):
        return []
    if f.get("state") != "ok" or f.get("items") is None:
        why = "還沒篩選" if f.get("state") in (None, "missing") else "篩選過期（AI 審稿重做過或篩選指示改過）"
        return ["", f"## 篩選 AI 意見：{why}", "打包時 AI 意見全部帶走" if why == "還沒篩選" else "不能打包，先重跑 review_filter"]
    items = f["items"]
    dropped = [x for x in items if not x["keep"]]
    lines = ["", f"## 篩選 AI 意見：老師看得到 {len(items) - len(dropped)} 則，篩掉 {len(dropped)} 則"]
    lines += [f"- 留 [{x['severity']}]{' ' + x['question_id'] if x.get('question_id') else ''}：{x.get('zh') or x['message']}　（{x.get('why') or ''}）" for x in items if x["keep"]]
    lines += ["", "## 篩掉的意見（不給老師看）"]
    lines += [f"- [{x['severity']}]{' ' + x['question_id'] if x.get('question_id') else ''}：{x.get('zh') or x['message']}　→ {x.get('why') or ''}" for x in dropped] or ["（沒有）"]
    return lines


def write_report(d, content):
    """把報告寫成 <set>/review-report.md；回傳報告。"""
    r = build_report(d, content)
    if r:
        (Path(d) / "review-report.md").write_text(to_markdown(r), encoding="utf-8")
    return r
