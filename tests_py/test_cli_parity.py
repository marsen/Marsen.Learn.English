"""CLI 全流程對照：同樣的指令序列，Node 版與 Python 版各跑一次，輸出訊息、結束碼、產生的每個檔案都要一致
（時間戳記與暫存路徑先正規化）。只在 Node 版還在、且有 node 時執行；Node 版移除後這個檔案一起刪。"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
pytestmark = pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "src" / "cli.mjs").exists(), reason="沒有 node 或 Node 版已移除")

TS = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")


class Side:
    def __init__(self, name, base, cmd):
        self.name, self.base, self.cmd = name, base, cmd
        base.mkdir(parents=True, exist_ok=True)

    def run(self, *args):
        p = subprocess.run([*self.cmd, *[str(a).replace("@", str(self.base)) for a in args]], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "QG_PYTHON": sys.executable})
        def clean(s):
            s = TS.sub("<T>", s.replace(str(self.base), "<TMP>").replace("node src/cli.mjs", "<CLI>").replace("python -m qgen", "<CLI>"))
            return "\n".join(l for l in s.split("\n") if not l.startswith("  <CLI> run "))  # run 是 Python 版新增的指令
        return p.returncode, clean(p.stdout), clean(p.stderr)

    def files(self):
        out = {}
        for f in sorted(self.base.rglob("*")):
            if f.is_file():
                rel = str(f.relative_to(self.base))
                data = f.read_bytes()
                try:
                    out[rel] = TS.sub("<T>", data.decode("utf-8").replace(str(self.base), "<TMP>"))
                except UnicodeDecodeError:
                    out[rel] = data
        return out


@pytest.fixture
def sides(tmp_path):
    return (Side("node", tmp_path / "node", ["node", "src/cli.mjs"]), Side("py", tmp_path / "py", [sys.executable, "-m", "qgen"]))


def both(sides, *args):
    a, b = (s.run(*args) for s in sides)
    assert a == b, f"指令 {args} 兩邊不一致\nnode  : {a}\npython: {b}"
    return a


def put(sides, rel, text):
    for s in sides:
        p = s.base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8") if isinstance(text, str) else p.write_bytes(text)


def assert_same_files(sides):
    a, b = ({k: v for k, v in s.files().items() if "/.qgen/" not in "/" + k} for s in sides)
    assert a.keys() == b.keys(), f"檔案清單不同：{sorted(set(a) ^ set(b))}"
    for k in a:
        assert a[k] == b[k], f"檔案內容不同：{k}"


def test_usage_and_unknown(sides):
    both(sides)
    both(sides, "nonsense")
    both(sides, "draw", "--topic", "no-such-topic")
    both(sides, "draw", "--seed", "1", "--variant", "nope", "--topic", "library-card")


def test_fresh_flow(sides):
    """抽籤 → plan → paper → script → validate → blind → status → review → accept，全程不要求題目品質，只要求兩邊行為一致。"""
    both(sides, "draw", "--seed", "7", "--out", "@/s1-flow-0001")
    assert_same_files(sides)
    code, out, err = both(sides, "generate", "plan", "@/s1-flow-0001")
    assert code == 3
    sk = json.loads((sides[0].base / "s1-flow-0001/skeleton.json").read_text())
    values = {"scenario": {"setting": "A desk.", "accent": "en-GB"},
              "values": [{"question_id": s["question_id"], "answer": f" Alpha{i} ", "accepted": [], **({"wrong_value": f"Beta{i}"} if s["trap"] in ("self_correction", "distractor") else {}), "note": "n"} for i, s in enumerate(sk["slots"])]}
    put(sides, "s1-flow-0001/responses/plan.json", json.dumps(values))
    both(sides, "generate", "plan", "@/s1-flow-0001")
    both(sides, "paper", "@/s1-flow-0001")
    both(sides, "preview", "@/s1-flow-0001")
    both(sides, "prompt", "plan", "@/s1-flow-0001")
    both(sides, "prompt", "script", "@/s1-flow-0001")
    assert both(sides, "generate", "script", "@/s1-flow-0001")[0] == 3
    put(sides, "s1-flow-0001/responses/script.json", (FIXTURES / "good-0001/script.json").read_text(encoding="utf-8"))
    both(sides, "generate", "script", "@/s1-flow-0001")
    assert both(sides, "validate", "@/s1-flow-0001")[0] == 1
    # 驗證沒過再重寫：重寫次數與上限
    for _ in range(3):
        both(sides, "generate", "script", "@/s1-flow-0001")
        both(sides, "validate", "@/s1-flow-0001")
    both(sides, "assemble", "script", "@/s1-flow-0001", "@/s1-flow-0001/responses/script.json")
    both(sides, "assemble", "script", "@/s1-flow-0001", "@/s1-flow-0001/responses/script.json", "--force", "--model", "x")
    assert both(sides, "generate", "blind", "@/s1-flow-0001")[0] == 3
    both(sides, "prompt", "blind", "@/s1-flow-0001", "--out", "@/blind-prompt.md")
    chk = {"answers": [{"question_id": s["question_id"], "answer": f"Alpha{i}" if i % 2 else "other", "alternatives": ["x"] if i == 3 else [], "confidence": "low" if i == 4 else "high"} for i, s in enumerate(sk["slots"])]}
    put(sides, "s1-flow-0001/responses/blind.json", json.dumps(chk))
    both(sides, "generate", "blind", "@/s1-flow-0001")
    both(sides, "blind", "@/s1-flow-0001")
    both(sides, "status", "@/s1-flow-0001")
    assert both(sides, "review", "@/s1-flow-0001", "--by", "Me")[0] == 1
    both(sides, "review", "@/s1-flow-0001")
    both(sides, "accept", "@/s1-flow-0001", "plan", "--note", "手動改")
    both(sides, "accept", "@/s1-flow-0001", "plan")
    both(sides, "status", "@/s1-flow-0001")
    both(sides, "status", "@/nowhere")
    assert_same_files(sides)


@pytest.mark.parametrize("fixture", ["good-0001", "set-sample"])
def test_valid_set_to_bundle(sides, fixture):
    """用 fixtures 的合格題組：stamp → validate → blind → review → 假錄音 → bundle，兩邊的 set.json 要逐字相同。"""
    src = FIXTURES / fixture
    for s in sides:
        shutil.copytree(src, s.base / "s1-fix-0001")
    both(sides, "stamp", "@/s1-fix-0001", "--model", "test")
    both(sides, "status", "@/s1-fix-0001")
    both(sides, "validate", "@/s1-fix-0001")
    if (src / "check.json").exists():
        both(sides, "blind", "@/s1-fix-0001")
    both(sides, "status", "@/s1-fix-0001")
    script = json.loads((src / "script.json").read_text(encoding="utf-8"))
    events = [{"type": "announce", "id": "a1", "start": 0, "end": 3, "text": "x"}]
    t = 3.0
    for turn in script["turns"]:
        events.append({"type": "turn", "id": turn["id"], "start": t, "end": t + 2, "text": turn["text"], "speaker": turn["speaker"]})
        t += 2
    events.append({"type": "pause", "id": "p1", "start": t, "end": t + 20, "seconds": 20, "questions": ["q01"], "group": 1})
    put(sides, "s1-fix-0001/audio/timing.json", json.dumps({"set_id": "s1-fix-0001", "total_seconds": t + 20, "events": events}))
    put(sides, "s1-fix-0001/audio/full.mp3", bytes(range(256)) * 80)
    assert both(sides, "bundle", "@/s1-fix-0001", "--out", "@/out")[0] == 1       # 沒審稿
    both(sides, "bundle", "@/s1-fix-0001", "--out", "@/out", "--allow-unreviewed")
    both(sides, "review", "@/s1-fix-0001", "--by", "Marsen")
    both(sides, "bundle", "@/s1-fix-0001", "--out", "@/out2")
    both(sides, "bundle", "@/s1-fix-0001")
    both(sides, "status", "@/s1-fix-0001")
    assert_same_files(sides)
