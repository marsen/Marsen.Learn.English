"""#308 量測：每一次執行（一份題組複本）的 token、品質訊號。唯讀，不呼叫 AI。

用法（在 repo 根目錄）：
  uv run python "docs/308-.../reviews/measure.py" --since 2026-12-01T04:00Z <題組資料夾> ...
只算 --since 之後的事件（複本裡從 qg-accept 帶來的舊事件不算）。輸出 CSV 到標準輸出。
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.steps.blind_compare import compare_blind  # noqa: E402

FIELDS = ["run", "calls", "total", "input", "cache_read", "output", "script_output", "cost_usd", "v_first_pass", "v_blocks",
          "b1", "b1_questions", "format_errors", "limit_hits", "review", "effort", "models"]


def measure(d, since):
    d = Path(d)
    ev = [json.loads(line) for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ev = [e for e in ev if e.get("at", "") >= since]
    gen = [e for e in ev if e.get("step") == "generate"]
    used = [e for e in gen if e.get("usage") and e["usage"].get("output") is not None]
    u = lambda k: sum(e["usage"].get(k) or 0 for e in used)
    val = [e for e in ev if e.get("step") == "validate"]
    redo = [e for e in ev if e.get("step") == "review_redo"]
    limit = [e for e in gen if e.get("code") and not (e.get("usage") or {}).get("output")]
    fmt = [e for e in gen if e.get("code") and (e.get("usage") or {}).get("output")]
    b1 = []
    ran_blind = any(e.get("kind") == "blind" for e in used)        # 沒跑到盲答（例如驗證沒過停下）就不算 B1：check.json 是複本帶來的舊檔
    if ran_blind and (d / "check.json").exists() and (d / "plan.json").exists():
        b1 = [i["question_id"] for i in compare_blind(json.loads((d / "plan.json").read_text()), json.loads((d / "check.json").read_text()))["issues"] if i["rule"] == "B1"]
    efforts = sorted({f"{e.get('kind')}={e['claude_args'][e['claude_args'].index('--effort') + 1]}" for e in used if "--effort" in (e.get("claude_args") or [])})
    models = sorted({f"{e.get('kind')}={e['usage'].get('model')}" for e in used if e.get("kind") in ("blind", "answer_fix")})
    return {"run": str(d), "calls": len(used), "total": u("input") + u("cache_write") + u("cache_read") + u("output"),
            "input": u("input") + u("cache_write"), "cache_read": u("cache_read"), "output": u("output"),
            "script_output": sum(e["usage"]["output"] for e in used if e.get("kind") == "script"),
            "cost_usd": round(sum(e["usage"].get("cost_usd") or 0 for e in used), 4),
            "v_first_pass": (val[0].get("block", 1) == 0) if val else None, "v_blocks": "/".join(r for e in val if e.get("block") for r in e.get("rules", [])),
            "b1": len(b1) if ran_blind else "沒跑到", "b1_questions": " ".join(b1), "format_errors": len(fmt) + len(list((d / "responses").glob("*.failed.txt"))),
            "limit_hits": len(limit), "review": "驗證沒過停下" if not ran_blind else "停下" if redo and redo[-1].get("redo") == "stop" else ("重做後過" if redo else "沒擋或補答案後過"),
            "effort": " ".join(efforts), "models": " ".join(models)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--since", required=True)
    p.add_argument("dirs", nargs="+")
    a = p.parse_args()
    w = csv.DictWriter(sys.stdout, FIELDS)
    w.writeheader()
    for d in a.dirs:
        w.writerow(measure(d, a.since))


if __name__ == "__main__":
    main()
