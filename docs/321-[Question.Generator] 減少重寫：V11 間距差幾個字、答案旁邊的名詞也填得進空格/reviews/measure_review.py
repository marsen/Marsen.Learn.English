"""#321 量測：每一次執行的 AI 審稿擋下項目（會擋打包的 ambiguity／consistency，warn 以上）。唯讀，不呼叫 AI。

用法（在 repo 根目錄）：
  uv run python "docs/321-.../reviews/measure_review.py" --since 20261201-120000 <題組資料夾> ...
--since 是備份檔名上的本機時間（responses/ai_review.<時間>.bak.json）；這之前的備份是複本帶來的舊檔，不算。
ai_review.json（最後一次審稿）只有這段時間有審稿事件才算。輸出 CSV：每一列一條擋下項目，給人逐條判斷是不是「旁邊的名詞也填得進空格」。
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.core.report import gate_findings  # noqa: E402


def reviews(d, since):
    d = Path(d)
    files = sorted(f for f in (d / "responses").glob("ai_review.*.bak.json") if f.name.split(".")[1] >= since)
    since_iso = f"{since[:4]}-{since[4:6]}-{since[6:8]}"   # 粗略：同一天有審稿事件就算最後一次
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    if any(e.get("kind") == "ai_review" and e.get("at", "") >= since_iso for e in ev) and (d / "responses" / "ai_review.json").exists():
        files.append(d / "responses" / "ai_review.json")
    return files


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--since", required=True)
    p.add_argument("dirs", nargs="+")
    a = p.parse_args()
    w = csv.writer(sys.stdout)
    w.writerow(["run", "review", "question_id", "category", "severity", "message"])
    for d in a.dirs:
        for f in reviews(d, a.since):
            for x in gate_findings(json.loads(f.read_text(encoding="utf-8"))):
                w.writerow([d, f.name, x.get("question_id"), x.get("category"), x.get("severity"), " ".join(str(x.get("message", "")).split())])


if __name__ == "__main__":
    main()
