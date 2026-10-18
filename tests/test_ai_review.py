"""AI 審稿（B 級自動化）：報告收齊示警、放行由程式判定、AI 放行誠實標示 kind: ai。"""
import json

from src.content import load_content
from src.core.report import build_report, collect_warnings, judge, to_markdown, write_report

from .test_run import qgen, stamped_fixture


def ok_response(d):
    ws = collect_warnings(d, load_content())
    return {"warning_resolutions": [{"id": w["id"], "ruling": "ok", "reason": "逐字稿 t03 明確說了，誤報"} for w in ws],
            "findings": [{"question_id": None, "category": "other", "severity": "info", "message": "小問題", "suggestion": ""}], "summary": "ok"}


def assemble(d, tmp_path, resp):
    f = tmp_path / "resp.json"
    f.write_text(json.dumps(resp))
    return qgen("assemble", "ai_review", d, f, "--model", "fake-m")


def test_report_lists_warnings_before_any_ai_review(tmp_path):
    d = stamped_fixture(tmp_path)
    r = write_report(d, load_content())
    assert r["verdict"] == "not_run" and (d / "review-report.md").exists()
    md = (d / "review-report.md").read_text(encoding="utf-8")
    assert "程式示警" in md and "AI 審稿還沒做" in md
    assert [w["id"] for w in r["warnings"]] == [f"w{n:02d}" for n in range(1, len(r["warnings"]) + 1)]


def test_judge_rules():
    ok = {"validate": "ok", "ai_review": "ok"}
    w = [{"id": "w01", "message": "m"}]
    good = {"warning_resolutions": [{"id": "w01", "ruling": "ok", "reason": "r"}], "findings": []}
    assert judge(good, w, ok)[0] == "pass"
    assert judge(None, w, {"validate": "ok", "ai_review": "missing"})[0] == "not_run"
    assert judge(good, w, {"validate": "ok", "ai_review": "stale"})[0] == "not_run"
    assert judge(good, w, {"validate": "failed", "ai_review": "ok"})[0] == "needs_human"
    assert judge({**good, "warning_resolutions": []}, w, ok)[0] == "needs_human"          # 示警沒被裁決
    assert judge({**good, "warning_resolutions": [{"id": "w01", "ruling": "problem", "reason": "r"}]}, w, ok)[0] == "needs_human"
    assert judge({**good, "warning_resolutions": [{"id": "w01", "ruling": "ok", "reason": " "}]}, w, ok)[0] == "needs_human"   # 沒理由
    assert judge({**good, "findings": [{"severity": "warn", "message": "x"}]}, w, ok)[0] == "needs_human"
    assert judge({**good, "findings": [{"severity": "info", "message": "x"}]}, w, ok)[0] == "pass"


def test_bad_ai_reply_is_rejected(tmp_path):
    d = stamped_fixture(tmp_path)
    code, _, err = assemble(d, tmp_path, {"warning_resolutions": [{"id": "w01", "ruling": "maybe"}], "findings": []})
    assert code != 0 and not (d / "ai_review.json").exists()


def test_ai_release_only_when_program_says_pass(tmp_path):
    d = stamped_fixture(tmp_path)
    content = load_content()
    # 沒做 AI 審稿 → 不能由 AI 放行
    code, _, err = qgen("review", d, "--accept-ai-review")
    assert code == 1 and "沒有通過" in err
    # AI 說有問題 → 不放行
    bad = ok_response(d)
    bad["findings"] = [{"question_id": "q01", "category": "ambiguity", "severity": "block", "message": "答案不唯一", "suggestion": ""}]
    assert assemble(d, tmp_path, bad)[0] == 0
    assert build_report(d, content)["verdict"] == "needs_human"
    assert qgen("review", d, "--accept-ai-review")[0] == 1
    assert "review" not in json.loads((d / "meta.json").read_text())["stages"]
    # AI 逐條放行 → 通過；蓋的章是 kind: ai，不是人
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert build_report(d, content)["verdict"] == "pass"
    code, out, err = qgen("review", d, "--accept-ai-review")
    assert code == 0 and "不是人工審核" in out
    stage = json.loads((d / "meta.json").read_text())["stages"]["review"]
    assert stage["kind"] == "ai" and stage["by"] == "ai:fake-m"
    # 打包：provenance 如實記錄
    code, _, err = qgen("bundle", d, "--out", tmp_path / "out")
    assert code == 0
    prov = json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    assert prov["review"]["kind"] == "ai" and prov["ai_review"]["model"] == "fake-m"


def test_human_review_is_kind_human_and_upstream_change_expires_ai_review(tmp_path):
    d = stamped_fixture(tmp_path)
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert qgen("review", d, "--by", "Marsen")[0] == 0
    assert json.loads((d / "meta.json").read_text())["stages"]["review"]["kind"] == "human"
    script = json.loads((d / "script.json").read_text())
    script["turns"][0]["text"] += " Um."
    (d / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False) + "\n")
    r = build_report(d, load_content())
    assert r["verdict"] in ("not_run", "needs_human")      # 逐字稿改過：AI 審稿過期，不能沿用舊結論


def test_run_gating_and_report_always_written(tmp_path):
    d = stamped_fixture(tmp_path)
    # 不加旗標：ai_review 略過；審稿前一定先產生報告並講出示警數
    code, _, err = qgen("run", d, "--out", tmp_path / "o1", "--human-review")
    assert code == 3 and "ai_review" in err and "手動模式不做" in err and "審稿報告" in err and (d / "review-report.md").exists()
    # --accept-ai-review 但 AI 還沒審：停下來等人，不蓋章
    code, _, err = qgen("run", d, "--out", tmp_path / "o2", "--accept-ai-review")
    assert code in (1, 3) and "review" not in json.loads((d / "meta.json").read_text())["stages"]
    # AI 回覆放進 responses → run 套用，通過後由 AI 放行並打包
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "ai_review.json").write_text(json.dumps(ok_response(d)))
    code, _, err = qgen("run", d, "--out", tmp_path / "o3", "--accept-ai-review")
    assert code == 0 and "AI 放行" in err and (tmp_path / "o3" / d.name / "set.json").exists()


def test_markdown_shows_rulings(tmp_path):
    d = stamped_fixture(tmp_path)
    assemble(d, tmp_path, ok_response(d))
    md = to_markdown(build_report(d, load_content()))
    assert "AI 發現" in md and "AI 摘要" in md


def test_notebook_review_mode_and_report_html(tmp_path, monkeypatch):
    from src import nb_state, nb_ui
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    assert nb_state.review_mode() == "human"
    nb_state.save_state(review="ai")
    assert nb_state.review_mode() == "ai"
    d = stamped_fixture(tmp_path)
    page = nb_ui.report_html(d)
    assert "審稿報告" in page and "程式示警" in page


def test_bundle_carries_warnings_and_ai_result_when_unreviewed(tmp_path):
    d = stamped_fixture(tmp_path)
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0
    prov = json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    assert prov["review"] is None and prov["ai_review"]["verdict"] == "pass"
    ws = collect_warnings(d, load_content())
    assert [w["id"] for w in prov["warnings"]] == [w["id"] for w in ws]
    assert all(w["ai_ruling"] == "ok" for w in prov["warnings"])
