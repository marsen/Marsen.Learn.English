"""聽錄音作答（#307，AI）：只給題目卷和 Whisper 從錄音聽到的文字，不給逐字稿、答案、evidence，讓 AI 模擬聽錄音的考生作答。
不在出題流程（run）裡：由 listen 指令呼叫（src/listen.py）。指示檔在同資料夾的 prompt.md（四個 section 共用）。
聽到的文字一輪一行，保留輪次編號和說話者代號（考生聽得出是誰在講；有輪次才對得回錄音的秒數）。"""
from ...core.prompt_kit import fill, read_step_prompt
from ..blind import form_text

KIND = "listen"


def build_listen_prompt(paper, heard_turns):
    """heard_turns：[{id, speaker, heard}]，id 不帶段落前綴。"""
    heard = "\n".join(f"{t['id']} {t['speaker']}: {t['heard']}" for t in heard_turns)
    return fill(read_step_prompt(KIND), {"FORM": form_text(paper), "HEARD": heard})
