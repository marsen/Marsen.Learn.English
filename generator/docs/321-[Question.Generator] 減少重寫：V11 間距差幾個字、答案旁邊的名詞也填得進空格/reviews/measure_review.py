"""#321 量測：每一次執行的 AI 審稿擋下項目（會擋打包的 ambiguity／consistency，warn 以上）。唯讀，不呼叫 AI。

用法（在 repo 根目錄）：
  uv run python "docs/321-.../reviews/measure_review.py" --since 2026-12-01T14:00Z <題組資料夾> ...
--since 是 events.jsonl 的 UTC 時間。這段時間跑了 N 次審稿（kind = ai_review 的 generate 事件），就取最後 N 份審稿
（responses/ai_review.<時間>.bak.json 照檔名排序，再加 ai_review.json）。
不用備份檔名的時間篩：檔名是「備份當下」的本機時間，複本帶來的舊 ai_review.json 會在這次第一次審稿時才被備份，
檔名落在這段時間之內（review-20261201-01 指出；第一版這樣篩，多算了 6 份舊審稿，它們都沒有擋下項目，結論不受影響）。
輸出 CSV：每一列一條擋下項目，給人逐條判斷是不是「旁邊的名詞也填得進空格」。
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
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    n = sum(1 for e in ev if e.get("step") == "generate" and e.get("kind") == "ai_review" and (e.get("usage") or {}).get("output") is not None
            and e.get("at", "") >= since)
    files = sorted((d / "responses").glob("ai_review.*.bak.json"))
    if (d / "responses" / "ai_review.json").exists():
        files.append(d / "responses" / "ai_review.json")
    return files[-n:] if n else []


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
