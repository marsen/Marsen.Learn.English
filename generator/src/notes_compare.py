"""notes-compare：一套填空題和同情境的其他套逐題對照，看有沒有問同一件事（#405）。只讀，不寫任何檔。

程式算得出來的只有兩個數：答案相同（忽略大小寫、單複數、英美拼法）、字面重疊（實詞重疊，規則和出題時同一份，core/notes.py）。
「換句話說問同一格」程式判不出來，所以兩邊的句子和答案都列出來給人看。
"""
from pathlib import Path

from .core.jsonio import read_json
from .core.notes import is_repeat, notes_in, overlap, same_variant_sets, same_word
from .errors import StepError
from .steps.base import Step

USAGE = "用法：notes-compare <題組資料夾>… [--with <sets 資料夾>]   （不給 --with 就和同一層的其他題組比）"


def compare_notes(new, old):
    """逐題比：每一題列出答案相同的舊題，和字面最像的舊題。回傳 {rows, same_answers, repeats}（後兩個是新題有幾題）。"""
    rows = []
    for n in new:
        same = [o for o in old if n["answer"] and o["answer"] and same_word(n["answer"], o["answer"])]
        near = max(old, key=lambda o: overlap(n["note"], o["note"])[::-1], default=None)
        rows.append({"new": n, "same_answer": same, "nearest": near, "repeat": bool(near) and any(is_repeat(n["note"], o["note"]) for o in old)})
    return {"rows": rows, "same_answers": sum(1 for r in rows if r["same_answer"]), "repeats": sum(1 for r in rows if r["repeat"])}


def _cell(n):
    return f"{n['question_id']} {n['note']}（{n['answer'] or '沒有答案'}）".replace("|", "\\|") if n else "—"


def _pair(name, new, other, old):
    r = compare_notes(new, old)
    lines = [f"### {name} 對 {other}：答案相同 {r['same_answers']} 題、字面重疊 {r['repeats']} 題", "",
             f"| {name} | 字面最像的 {other} | 答案相同 | 字面重疊 |", "| --- | --- | --- | --- |"]
    for x in r["rows"]:
        lines.append(f"| {_cell(x['new'])} | {_cell(x['nearest'])} | {'、'.join(o['question_id'] for o in x['same_answer'])} | {'是' if x['repeat'] else ''} |")
    return "\n".join([*lines, "", f"{other} 全部：", *[f"- {_cell(o)}" for o in old], ""]), r


def compare_with_siblings(d, sets_dir):
    """一套題對 sets_dir 裡同主題、同情境每一套的對照（markdown）。"""
    d = Path(d)
    sk = read_json(d / "skeleton.json")
    new = notes_in(d)
    if not new:
        raise StepError(f"{d.name} 沒有筆記或表格的填空題（單選、配對，或還沒出題）", 2)
    others = [(o.name, notes_in(o)) for o in same_variant_sets(sets_dir, sk["topic"], sk["variant"], skip=d)]
    others = [(name, notes) for name, notes in others if any(n["answer"] for n in notes)]
    head = f"## {d.name}（{sk['topic']}／{sk['variant']}）"
    if not others:
        return f"{head}\n\n{sets_dir} 沒有同情境的其他題組。\n"
    parts = [_pair(d.name, new, name, notes) for name, notes in others]
    summary = ["| 對哪一套 | 答案相同 | 字面重疊 |", "| --- | --- | --- |",
               *[f"| {name} | {r['same_answers']} | {r['repeats']} |" for (name, _), (_, r) in zip(others, parts)]]
    return "\n".join([head, "", *summary, "", *[text for text, _ in parts]])


def _run(ctx):
    sets = [Path(a).expanduser().resolve() for a in ctx["args"]]
    if not sets or ctx["flags"].get("with") is True:
        raise StepError(USAGE, 2)
    for d in sets:
        if not (d / "skeleton.json").exists():
            raise StepError(f"{d} 不是題組資料夾（沒有 skeleton.json）", 2)
    given = ctx["flags"].get("with")
    return {"stdout": "\n".join(compare_with_siblings(d, Path(given).expanduser().resolve() if given else d.parent) for d in sets)}


notes_compare = Step(name="notes-compare", kind="command", needs=[], produces=[], run=_run)
