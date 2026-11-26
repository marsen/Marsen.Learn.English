"""步驟：blind（AI）— 盲答
讀：paper.json、script.json　寫：check.json
用一個全新的 AI 對話，只給題目卷與逐字稿，不給答案，讓它模擬考生作答。
之後由 blind_compare 與標準答案比對。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
"""

from ...core.choice import paper_text
from ...core.prompt_kit import fill, read_step_prompt, section_of
from ..base import Step



def build_blind_prompt(paper, script, section=1):
    """盲答只拿到題目卷與逐字稿的 turns，不給 evidence、不給答案。section 決定用哪個指示檔（和指紋同源，#304）。"""
    transcript = "\n".join(f"{t['speaker']}: {t['text']}" for t in script["turns"])
    if "blocks" in paper:        # 單選、配對：選項由程式畫進題目，blind/prompt.md 不動；每題回一個字母
        form = paper_text(paper) + "\n\nFor every question above, the answer you write is ONE LETTER only (the letter of the option you choose)."
        return fill(read_step_prompt("blind", section), {"FORM": form, "TRANSCRIPT": transcript})
    lines = [f"Title: {paper['title']}", f"Instruction: {paper['instruction']}"]
    for r in paper["rows"]:
        line = " ".join(f"[{p['blank']}] ______" if p.get("blank") else p["text"] for p in r["parts"])
        body = line if r.get("inline") else f"{r['label']}: {line}"
        lines.append(f"- {body}" + (f"   (section: {r['section']})" if r.get("section") else ""))
    transcript = "\n".join(f"{t['speaker']}: {t['text']}" for t in script["turns"])
    return fill(read_step_prompt("blind", section), {"FORM": "\n".join(lines), "TRANSCRIPT": transcript})


STEP = Step(
    name="blind", kind="ai", needs=["paper.json", "script.json"], produces="check.json", stage="blind", chain="blind", response="blind",
    stage_extra={"warnings": None},     # 還沒比對，警示數先留空
    retries=False,
    prompt=lambda load, topic, profile: build_blind_prompt(load("paper.json"), load("script.json"), section_of(load("skeleton.json"))),
    assemble=lambda load, input, set_id: {"set_id": set_id, **input},
)
