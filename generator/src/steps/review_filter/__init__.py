"""步驟：review_filter（AI，選用，接在 ai_review 後面）— 篩選 AI 審稿的意見
讀：ai_review.json，以及題目卷、逐字稿、要打包出去的答案清單　寫：review_filter.json
審稿的 AI 太嚴格，老師會被意見淹沒（#278）。另一個全新的 AI 對話逐則判斷「值得老師看嗎」，只能留或刪，不能新增或改寫。
- 只送 info 級的意見；warn、block 由程式一律保留（放行規則 judge()／gate 只看 warn 以上，所以篩選前後的結論一定相同）
- 沒有 info 的段不呼叫 AI，直接登記「全部保留」
- 篩選看得到該段的計分規則：直接讀 ai_review 指示檔的〈How answers are marked〉（prompt_part），不另外複製
- 留下和刪掉的都記在 review_filter.json，每則有理由；打包（bundle）只帶留下的，刪掉的留在本機紀錄（review-report.md）
提示詞在同資料夾的 prompt.md，四個 section 共用。完整考卷的回填（src/backfill_filter.py）也用這裡的 builder。
"""
import json

from ...core.answer import drop_over_limit, full_key, instruction_limit, read_fixes
from ...core.artifact import hash_of
from ...core.jsonio import read_json
from ...core.prompt_kit import fill, prompt_part, read_step_prompt, section_of
from ...errors import AssembleError
from ..base import Step

KIND = "review_filter"
MARKING = "How answers are marked"
SENT = "info"                      # 只有這個等級送 AI 判斷；其他等級由程式一律保留
KEPT_BY_PROGRAM = "warn／block 等級一律保留，不送篩選"


def section_text(section, paper, turns, answers):
    """一段的資料：題目卷、逐字稿、答案清單、計分規則（讀 ai_review 指示檔的同一節）。"""
    key = "\n".join(f"- {a['question_id']}: {a['answer']!r} (also accepted: {a.get('accepted') or []}); marking={a.get('answer_policy')}" for a in answers)
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}" for t in turns)
    return "\n\n".join([f"## Section {section}", f"### Question paper\n{json.dumps(paper, ensure_ascii=False)}", f"### Transcript\n{transcript}",
                        f"### Answer key\n{key}", f"### {MARKING}\n{prompt_part('ai_review', MARKING, section)}"])


def note_text(n, note):
    where = note.get("question_id") or "whole section"
    return f"[{n}] Section {note['section']}, {where}: {note.get('message', '')}\nSuggestion: {note.get('suggestion') or '(none)'}"


def build_filter_prompt(sections, notes):
    """sections：[{section, paper, turns, answers}]；notes：要篩的意見 [{section, question_id, message, suggestion}]，照順序編號 1..N。"""
    return fill(read_step_prompt(KIND), {"SECTIONS": "\n\n".join(section_text(s["section"], s["paper"], s["turns"], s["answers"]) for s in sections),
                                         "NOTES": "\n\n".join(note_text(n, x) for n, x in enumerate(notes, 1))})


def sent_to_ai(findings):
    """要送 AI 判斷的意見：(在 findings 裡的位置, 意見)。"""
    return [(i, f) for i, f in enumerate(findings) if f.get("severity") == SENT]


def check_reply(reply, count):
    """檢查 AI 回覆：{"notes": [...]}，n 剛好是 1..count、keep 是 true／false。不合就丟 AssembleError（不採信，不默默刪意見）。"""
    notes = reply.get("notes") if isinstance(reply, dict) else reply
    if not isinstance(notes, list):
        raise AssembleError("回覆要有 notes 陣列")
    if [x.get("n") if isinstance(x, dict) else None for x in notes] != list(range(1, count + 1)):
        raise AssembleError(f"notes 的 n 要剛好是 1 到 {count}，照順序")
    bad = [x["n"] for x in notes if not isinstance(x.get("keep"), bool)]
    if bad:
        raise AssembleError(f"notes 第 {'、'.join(map(str, bad))} 則的 keep 不是 true／false")
    return notes


def filter_items(findings, reply):
    """每則意見一筆（順序同 findings）：{n, question_id, severity, category, message, keep, by, kind, zh, why}。
    n 是送 AI 時的編號（沒送的是 None）；by 是誰決定的（ai／program）。reply 是 AI 回覆（沒有要送的意見時可以是 None）。"""
    sent = sent_to_ai(findings)
    verdicts = dict(zip((i for i, _ in sent), check_reply(reply, len(sent)) if sent else []))
    items = []
    for i, f in enumerate(findings):
        base = {k: f.get(k) for k in ("question_id", "severity", "category", "message")}
        v = verdicts.get(i)
        if v is None:
            items.append({"n": None, **base, "keep": True, "by": "program", "kind": None, "zh": "", "why": KEPT_BY_PROGRAM})
        else:
            items.append({"n": v["n"], **base, "keep": v["keep"], "by": "ai", "kind": v.get("kind"), "zh": str(v.get("zh") or ""), "why": str(v.get("why") or "")})
    return items


def kept(findings, items):
    """篩選後留下的意見（保持原本的順序與內容）。"""
    if len(items) != len(findings):
        raise ValueError("篩選紀錄和 AI 審稿的意見則數不同")
    return [f for f, x in zip(findings, items) if x["keep"]]


def _set_section(load, d):
    """題組資料夾 → 給 builder 的一段：答案清單和打包出去的一樣（含 AI 補的、冠詞寫法，剔除超字數的）。"""
    paper, script = load("paper.json"), load("script.json")
    key = drop_over_limit(full_key(load("plan.json"), paper, read_fixes(d)), instruction_limit(paper))[0]
    section = section_of(read_json(d / "skeleton.json") if (d / "skeleton.json").exists() else None)
    return {"section": section, "paper": paper, "turns": script["turns"], "answers": key["answers"]}


def build_step_prompt(load, d):
    s = _set_section(load, d)
    notes = [{**f, "section": s["section"]} for _, f in sent_to_ai(load("ai_review.json")["findings"])]
    return build_filter_prompt([s], notes)


def no_call_reply(load):
    """沒有 info 級的意見：不用問 AI，直接當成回覆 {"notes": []}（全部由程式保留）。有要問的就回傳 None。"""
    return None if sent_to_ai(load("ai_review.json")["findings"]) else {"notes": []}


def assemble_review_filter(load, input, set_id):
    ai = load("ai_review.json")
    return {"set_id": set_id, "ai_review_hash": hash_of(ai), "items": filter_items(ai["findings"], input)}


STEP = Step(
    name=KIND, kind="ai", needs=["ai_review.json", "paper.json", "plan.json", "script.json"], produces="review_filter.json",
    stage=KIND, chain=KIND, response=KIND, retries=False, with_content=True,
    prompt=lambda load, topic, profile, content=None, d=None: build_step_prompt(load, d),
    assemble=assemble_review_filter, local=lambda load: no_call_reply(load),
)
