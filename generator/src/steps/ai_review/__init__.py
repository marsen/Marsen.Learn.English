"""步驟：ai_review（AI，選用）— 獨立 AI 審稿
讀：題目卷、逐字稿、標準答案、證據句、盲答，以及程式的示警清單　寫：ai_review.json
用一個全新的 AI 對話，扮演沒看過這份題的審稿人：逐條裁決程式的示警（真問題或誤報），並找出其他問題。
放行與否不由 AI 說了算：由 core/report.py 的 judge() 依規則判定（每條示警都裁決為沒問題、且沒有 warn／block 級發現才算通過）。
給 AI 的 prompt 樣板在同資料夾的 prompt.md。
"""

from ...core.answer import ARTICLE_RULE, TIMES_RULE, drop_over_limit, full_key, instruction_limit, note_of, read_added, takes_article, times_variants
from ...core.choice import option_text, paper_text, questions_of
from ...core.jsonio import read_json
from ...core.read_as import spoken_hint
from ...core.prompt_kit import fill, read_step_prompt, section_of
from ...core.report import RULINGS, SEVERITIES, collect_warnings
from ...errors import AssembleError
from ..base import Step



def _form(paper):
    if "blocks" in paper:
        return paper_text(paper)
    lines = [f"Title: {paper['title']}", f"Instruction: {paper['instruction']}"]
    for r in paper["rows"]:
        line = " ".join(f"[{p['blank']}] ______" if p.get("blank") else p["text"] for p in r["parts"])
        lines.append(f"- {line if r.get('inline') else r['label'] + ': ' + line}")
    return "\n".join(lines)


def build_ai_review_prompt(load, content, d):
    paper, script = load("paper.json"), load("script.json")
    # 給審稿看的答案清單跟打包出去的一樣：超字數的寫法打包時會剔除（#309），不給 AI 看，免得它回報成問題
    plan = drop_over_limit(full_key(load("plan.json"), paper, read_added(d), articles=False), instruction_limit(paper))[0]
    blind = {b["question_id"]: b for b in (load("check.json").get("answers") if (d / "check.json").exists() else [])}
    evidence = {e["question_id"]: e for e in script.get("evidence", [])}
    answers, ev_lines, blind_lines = [], [], []
    on_paper = {x["question_id"]: x for x in questions_of(paper)} if "blocks" in paper else {}
    for a in plan["answers"]:
        q = a["question_id"]
        e = evidence.get(q)
        note = note_of(a, e)
        if q in on_paper:       # 單選、配對：答案是字母，把那個選項的文字一起給審稿的人
            answers.append(f"- {q}: answer={a['answer']!r} ({option_text(on_paper[q], a['answer'])!r}); marking={a['answer_policy']}; trap={a['trap']}"
                           + (f"; writer's note: {note}" if note else ""))
        else:
            answers.append(f"- {q}: answer={a['answer']!r}; also accepted={a.get('accepted') or []}; marking={a['answer_policy']}; trap={a['trap']}"
                           + (f"; {ARTICLE_RULE}" if takes_article(a) else "") + (f"; {TIMES_RULE}" if times_variants(a, paper) else "")
                           + (f"; wrong value spoken first={a['wrong_value']!r}" if a.get("wrong_value") else "") + (f"; writer's note: {note}" if note else ""))
        ev_lines.append(f"- {q}: turn {e['turn']}: {e['quote']!r}" if e else f"- {q}: (no evidence recorded)")
        b = blind.get(q)
        blind_lines.append(f"- {q}: {b['answer']!r} (alternatives {b.get('alternatives') or []}, confidence {b.get('confidence')})" if b else f"- {q}: (no blind answer)")
    warnings = collect_warnings(d, content)
    w_lines = [f"- {w['id']} [{w['source']} {w['rule']}]" + (f" {w['question_id']}" if w.get("question_id") else "") + f": {w['message_en']}" for w in warnings] or ["(none)"]
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}{spoken_hint(t)}" for t in script["turns"])   # 有寫念法（#310）才多一段
    section = section_of(read_json(d / "skeleton.json") if (d / "skeleton.json").exists() else None)
    return fill(read_step_prompt("ai_review", section), {"FORM": _form(paper), "TRANSCRIPT": transcript, "ANSWERS": "\n".join(answers),
                                    "EVIDENCE": "\n".join(ev_lines), "BLIND": "\n".join(blind_lines), "WARNINGS": "\n".join(w_lines)})


def assemble_ai_review(input, set_id):
    """檢查 AI 回覆的格式；不合格式就丟 AssembleError（不採信、不存檔）。"""
    if not isinstance(input, dict):
        raise AssembleError("回覆不是 JSON 物件")
    res, findings = input.get("warning_resolutions"), input.get("findings")
    if not isinstance(res, list) or not isinstance(findings, list):
        raise AssembleError("回覆要有 warning_resolutions 與 findings 兩個陣列")
    for r in res:
        if not isinstance(r, dict) or not r.get("id") or r.get("ruling") not in RULINGS:
            raise AssembleError(f"warning_resolutions 裡有不合格的項目：{r!r}（ruling 只能是 {' 或 '.join(RULINGS)}）")
    for f in findings:
        if not isinstance(f, dict) or f.get("severity") not in SEVERITIES or not str(f.get("message", "")).strip():
            raise AssembleError(f"findings 裡有不合格的項目：{f!r}（severity 只能是 {'、'.join(SEVERITIES)}，且要有 message）")
    return {"set_id": set_id, "warning_resolutions": res, "findings": findings, "summary": str(input.get("summary") or "")}


STEP = Step(
    name="ai_review", kind="ai", needs=["paper.json", "plan.json", "script.json", "check.json"], produces="ai_review.json",
    stage="ai_review", chain="ai_review", response="ai_review", retries=False, with_content=True,
    prompt=lambda load, topic, profile, content=None, d=None: build_ai_review_prompt(load, content, d),
    assemble=lambda load, input, set_id: assemble_ai_review(input, set_id),
)
