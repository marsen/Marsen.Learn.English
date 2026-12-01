"""#308 補答案換模型：拿存下來的 prompts/answer_fix.md 重播給別的模型，和 Opus 當時的回覆（responses/answer_fix.json）比。

用法（在 repo 根目錄；會呼叫 claude，花 token）：
  uv run python "docs/308-.../reviews/replay_answer_fix.py" --models claude-sonnet-5-5 claude-haiku-5-5 --times 2 <題組資料夾> ...
每次在新的暫存資料夾呼叫，不動原本的題組。輸出 CSV 到標準輸出。
"""
import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.errors import ProviderError  # noqa: E402
from src.providers.text import get_text_provider  # noqa: E402


def norm(data):
    fixes = (data or {}).get("fixes") or []
    return {x.get("problem"): (x.get("fix_in"), sorted(str(a).lower() for a in (x.get("add") or []))) for x in fixes if isinstance(x, dict)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--times", type=int, default=2)
    p.add_argument("dirs", nargs="+")
    a = p.parse_args()
    w = csv.writer(sys.stdout)
    w.writerow(["set", "model", "try", "total", "output", "cost_usd", "same_fix_in", "same_add", "reply", "opus"])
    for d in map(Path, a.dirs):
        prompt = (d / "prompts" / "answer_fix.md").read_text(encoding="utf-8")
        opus = norm(json.loads((d / "responses" / "answer_fix.json").read_text(encoding="utf-8")))
        for m in a.models:
            gen = get_text_provider("claude", model=m)["generate"]
            for n in range(1, a.times + 1):
                with tempfile.TemporaryDirectory(prefix="qgen-replay-") as tmp:
                    try:
                        out = gen("answer_fix", prompt, tmp)
                        data, u = out["data"], out["event"]["usage"] or {}
                    except ProviderError as e:
                        data, u = None, (getattr(e, "event", None) or {}).get("usage") or {}
                got = norm(data)
                total = sum(u.get(k) or 0 for k in ("input", "cache_write", "cache_read", "output"))
                w.writerow([d.name if d.name != "s1-car-0003" else str(d), m, n, total, u.get("output"), u.get("cost_usd"),
                            all(got.get(k, (None,))[0] == v[0] for k, v in opus.items()) and len(got) == len(opus),
                            all(got.get(k, (None, None))[1] == v[1] for k, v in opus.items()),
                            json.dumps(got, ensure_ascii=False), json.dumps(opus, ensure_ascii=False)])
                sys.stdout.flush()


if __name__ == "__main__":
    main()
