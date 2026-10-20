"""文字提供者「人工模式」：把 prompt 存成檔案，由人（或 Claude Code）交給 AI，
再把 AI 的回覆存成 <set>/responses/<kind>.json；下次執行就會讀到並組回題組。"""
from pathlib import Path

from ...core.jsonio import read_json


def create_manual_provider(**_ignored):
    def generate(kind, prompt, dir):
        d = Path(dir)
        response_file = d / "responses" / f"{kind}.json"
        if response_file.exists():
            return {"status": "done", "data": read_json(response_file)}
        prompt_file = d / "prompts" / f"{kind}.md"
        prompt_file.parent.mkdir(parents=True, exist_ok=True)
        prompt_file.write_text(prompt, encoding="utf-8")
        return {
            "status": "pending", "prompt_file": prompt_file, "response_file": response_file,
            "instructions": f"已寫入 {prompt_file}。把它交給 AI（建議全新的對話），把回覆的 JSON 存成 {response_file}，再執行一次同樣的指令。",
        }

    return {"name": "manual", "generate": generate}
