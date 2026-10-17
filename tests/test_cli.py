"""命令列（python -m src）的逐指令流程：結束碼、關鍵訊息、產生的檔案。
（原本是和 Node 版逐字對照的測試；Node 版移除後，改成只檢查 Python 版自己的行為。）"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


from tests.test_run import plan_response, stamped_fixture

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
TS = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")


def qgen(*args, env_results=None):
    env = os.environ.copy()
    if env_results:
        env["QG_RESULTS"] = str(env_results)          # 不給 --out 時成品放這裡，不要寫進真正的 results/
    p = subprocess.run([sys.executable, "-m", "src", *map(str, args)], cwd=ROOT, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr


def test_usage_and_unknown_command():
    code, out, _ = qgen()
    assert code == 0 and "用法" in out and "run <set 資料夾>" in out and "bundle" in out
    assert qgen("nonsense")[0] == 0                                   # 不認得的指令 → 顯示用法
    code, _, err = qgen("draw", "--topic", "no-such-topic")
    assert code == 2 and "沒有這個主題" in err
    assert qgen("draw", "--seed", "1", "--variant", "nope", "--topic", "library-card")[0] == 2


def test_fresh_flow_exit_codes_and_files(tmp_path):
    d = tmp_path / "s1-flow-0001"
    assert qgen("draw", "--seed", "7", "--out", d)[0] == 0
    assert {p.name for p in d.iterdir()} >= {"skeleton.json", "paper.json", "preview.html", "meta.json"}
    code, out, _ = qgen("generate", "plan", d)
    assert code == 3 and "responses/plan.json" in out and (d / "prompts" / "plan.md").exists()   # 等人貼 AI 回覆
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "plan.json").write_text(json.dumps(plan_response(d)))
    assert qgen("generate", "plan", d)[0] == 0 and (d / "plan.json").exists()
    assert qgen("paper", d)[0] == 0 and qgen("preview", d)[0] == 0
    assert "Task" in qgen("prompt", "script", d)[1]                   # prompt 直接印到標準輸出
    assert qgen("generate", "script", d)[0] == 3
    shutil.copy(FIXTURES / "set-sample" / "script.json", d / "responses" / "script.json")
    assert qgen("generate", "script", d)[0] == 0
    assert qgen("validate", d)[0] == 1                                # 這份逐字稿和這次抽到的題目對不上 → 一定不過
    code, out, _ = qgen("validate", d)
    assert "未通過" in out
    # 驗證沒過後重寫：次數記在 meta，用完會擋下
    for _ in range(2):
        shutil.copy(FIXTURES / "set-sample" / "script.json", d / "responses" / "script.json")
        assert qgen("generate", "script", d, "--force")[0] in (0, 1)
    assert json.loads((d / "meta.json").read_text())["retries"]["script"] >= 1
    assert qgen("assemble", "script", d, d / "responses" / "script.json", "--force", "--model", "x")[0] == 0
    # 盲答
    assert qgen("generate", "blind", d)[0] == 3
    sk = json.loads((d / "skeleton.json").read_text())
    chk = {"answers": [{"question_id": s["question_id"], "answer": f"Alpha{i}" if i % 2 else "other", "alternatives": ["x"] if i == 3 else [], "confidence": "low" if i == 4 else "high"} for i, s in enumerate(sk["slots"])]}
    (d / "responses" / "blind.json").write_text(json.dumps(chk))
    assert qgen("generate", "blind", d)[0] == 0
    code, out, _ = qgen("blind", d)
    assert code == 0 and "警示" in out
    code, out, _ = qgen("status", d)
    assert code == 0 and "skeleton" in out and "blind" in out
    assert qgen("review", d, "--by", "Me")[0] == 1                    # 驗證沒過 → 不能審稿
    assert qgen("review", d)[0] == 2                                  # 沒給姓名
    assert qgen("accept", d, "plan", "--note", "手動改")[0] == 0
    assert qgen("accept", d, "plan")[0] == 2                          # 沒寫原因
    assert qgen("status", tmp_path / "nowhere")[0] != 0


def test_valid_set_to_bundle(tmp_path):
    """合格題組：沒審稿不能打包、--allow-unreviewed 可以、審稿後可以，產出 set.json 與 audio.mp3。"""
    d = stamped_fixture(tmp_path)
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 1
    code, out, _ = qgen("bundle", d, "--out", tmp_path / "out", "--allow-unreviewed")
    assert code == 0 and (tmp_path / "out" / d.name / "set.json").exists() and (tmp_path / "out" / d.name / "audio.mp3").exists()
    assert json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]    # 來源紀錄在
    assert qgen("review", d, "--by", "Marsen")[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out2")[0] == 0
    code, out, _ = qgen("bundle", d, "--allow-unreviewed", env_results=tmp_path / "res")   # 沒給 --out → 放 QG_RESULTS/out
    assert code == 0 and (tmp_path / "res" / "out" / d.name / "set.json").exists()
    code, out, _ = qgen("status", d)
    assert code == 0 and "Marsen" in out
