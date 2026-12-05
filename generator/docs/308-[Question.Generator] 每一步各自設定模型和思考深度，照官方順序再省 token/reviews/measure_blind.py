"""#308 盲答換模型：比較同一份稿子 Opus 的盲答和換模型的盲答。唯讀，不呼叫 AI。

用法：uv run python ".../measure_blind.py" results/measure-308/blind-<模型>/*/
複本名稱 <組>-<題組>-<第幾次> 對回 results/measure-308/<組>/<題組>-<第幾次>（Opus 那次）。
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.steps.blind_compare import compare_blind  # noqa: E402


def last_blind(d):
    ev = [json.loads(x) for x in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    b = [e for e in ev if e.get("step") == "generate" and e.get("kind") == "blind" and (e.get("usage") or {}).get("output") is not None]
    return b[-1]["usage"] if b else None


def b1(d, rule="B1"):
    plan, check = json.loads((d / "plan.json").read_text()), json.loads((d / "check.json").read_text())
    return sorted(i["question_id"] for i in compare_blind(plan, check)["issues"] if i["rule"] == rule)


def tok(u):
    return sum(u.get(k) or 0 for k in ("input", "cache_write", "cache_read", "output"))


w = csv.writer(sys.stdout)
w.writerow(["copy", "model", "b1", "opus_b1", "b2", "opus_b2", "total", "opus_total", "output", "opus_output", "cost_usd", "opus_cost_usd"])
for c in map(Path, sys.argv[1:]):
    grp, rest = c.name.split("-", 1)
    src = c.parents[1] / grp / rest
    u, o = last_blind(c), last_blind(src)
    w.writerow([c.name, u.get("model"), " ".join(b1(c)), " ".join(b1(src)), " ".join(b1(c, "B2")), " ".join(b1(src, "B2")),
                tok(u), tok(o), u.get("output"), o.get("output"), round(u.get("cost_usd") or 0, 5), round(o.get("cost_usd") or 0, 5)])
