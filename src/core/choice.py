"""單選、配對題（Section 2、3）共用的小工具：判斷是不是選擇題的題組、把題目卷的區塊畫成文字、查選項。
題目卷的區塊格式見 schema/exam.schema.json（choice_block、matching_block）。"""

CHOICE_TYPES = ("choice", "matching")
CHOICE_KEYS = ["A", "B", "C"]            # 單選每題剛好三個選項（格式 3.0 的規定）
MATCHING_EXTRA = 2                       # 配對的選項至少比題目多幾個（格式 3.0 的規定）
CHOICE_INSTRUCTION = "Choose the correct letter, A, B or C."
_COUNT_WORDS = {1: "ONE", 2: "TWO", 3: "THREE", 4: "FOUR", 5: "FIVE", 6: "SIX", 7: "SEVEN", 8: "EIGHT", 9: "NINE", 10: "TEN"}


def is_choice(items):
    """這套題是不是單選、配對（看骨架的 slots 或 plan 的 answers）。"""
    return any(i.get("type") in CHOICE_TYPES for i in items or [])


def matching_instruction(question, n_items, keys):
    """配對區塊的說明。不寫題號：合成完整考卷時題號會位移，說明文字不會跟著改。"""
    return f"{question.strip()} Choose {_COUNT_WORDS.get(n_items, n_items)} answers from the box and write the correct letter, {keys[0]}-{keys[-1]}, next to each question."


def questions_of(paper):
    """題目卷每一題：[{question_id, type, text, options: [{key, text}]}]，照題目卷的順序。"""
    out = []
    for b in paper["blocks"]:
        if b["type"] == "choice":
            out += [{"question_id": q["question_id"], "type": "choice", "text": q["stem"], "options": q["options"]} for q in b["questions"]]
        elif b["type"] == "matching":
            out += [{"question_id": q["question_id"], "type": "matching", "text": q["text"], "options": b["options"]} for q in b["items"]]
    return out


def option_text(question, key):
    return next((o["text"] for o in question["options"] if o["key"] == key), None)


def paper_text(paper):
    """題目卷畫成文字（給 AI 看：寫稿、盲答、審稿共用），不含答案。"""
    lines = [f"Title: {paper['title']}"]
    for b in paper["blocks"]:
        if b["type"] == "choice":
            lines.append(f"\nMultiple choice. {b['instruction']}")
            for q in b["questions"]:
                lines.append(f"[{q['question_id']}] {q['stem']}")
                lines += [f"    {o['key']}  {o['text']}" for o in q["options"]]
        elif b["type"] == "matching":
            lines.append(f"\nMatching. {b['instruction']}")
            lines += [f"    {o['key']}  {o['text']}" for o in b["options"]]
            lines += [f"[{q['question_id']}] {q['text']}  ______" for q in b["items"]]
    return "\n".join(lines)
