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


def test_verdict_is_computed_by_program_and_travels_with_bundle(tmp_path):
    d = stamped_fixture(tmp_path)
    content = load_content()
    bad = ok_response(d)
    bad["findings"] = [{"question_id": "q01", "category": "ambiguity", "severity": "block", "message": "答案不唯一", "suggestion": ""}]
    assert assemble(d, tmp_path, bad)[0] == 0
    assert build_report(d, content)["verdict"] == "needs_human"
    # 有疑慮的題組照樣打包，結論帶走
    assert qgen("bundle", d, "--out", tmp_path / "o1")[0] == 0
    prov = json.loads((tmp_path / "o1" / d.name / "set.json").read_text())["provenance"]
    assert prov["ai_review"]["verdict"] == "needs_human" and "review" not in prov
    # AI 逐條放行 → 程式判定 pass
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert build_report(d, content)["verdict"] == "pass"
    assert qgen("bundle", d, "--out", tmp_path / "o2")[0] == 0
    prov = json.loads((tmp_path / "o2" / d.name / "set.json").read_text())["provenance"]
    assert prov["ai_review"]["verdict"] == "pass" and prov["ai_review"]["model"] == "fake-m"


def test_upstream_change_expires_ai_review(tmp_path):
    d = stamped_fixture(tmp_path)
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    script = json.loads((d / "script.json").read_text())
    script["turns"][0]["text"] += " Um."
    (d / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False) + "\n")
    r = build_report(d, load_content())
    assert r["verdict"] in ("not_run", "needs_human")      # 逐字稿改過：AI 審稿過期，不能沿用舊結論


def test_run_gating_and_report_always_written(tmp_path):
    d = stamped_fixture(tmp_path)
    # 手動模式不做 AI 審稿；打包前一定先產生報告並講出示警數
    code, _, err = qgen("run", d, "--out", tmp_path / "o1")
    assert code == 0 and "ai_review" in err and "手動模式不做" in err and "審稿報告" in err and (d / "review-report.md").exists()
    # AI 回覆放進 responses → run 套用，結論隨成品帶走
    (d / "responses").mkdir(exist_ok=True)
    (d / "responses" / "ai_review.json").write_text(json.dumps(ok_response(d)))
    code, _, err = qgen("run", d, "--out", tmp_path / "o3")
    assert code == 0 and "▶ ai_review" in err
    assert json.loads((tmp_path / "o3" / d.name / "set.json").read_text())["provenance"]["ai_review"]["verdict"] == "pass"


def test_markdown_shows_rulings(tmp_path):
    d = stamped_fixture(tmp_path)
    assemble(d, tmp_path, ok_response(d))
    md = to_markdown(build_report(d, load_content()))
    assert "AI 發現" in md and "AI 摘要" in md


def test_bundle_carries_warnings_with_ai_rulings(tmp_path):
    d = stamped_fixture(tmp_path)
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0
    prov = json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    ws = collect_warnings(d, load_content())
    assert [w["id"] for w in prov["warnings"]] == [w["id"] for w in ws]
    assert all(w["ai_ruling"] == "ok" for w in prov["warnings"])


def test_bundle_carries_ai_findings(tmp_path):
    d = stamped_fixture(tmp_path)
    assert assemble(d, tmp_path, ok_response(d))[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0
    sj = json.loads((tmp_path / "out" / d.name / "set.json").read_text())
    assert sj["schema_version"] == 2
    assert sj["provenance"]["ai_review"]["findings"] == [
        {"question_id": None, "category": "other", "severity": "info", "message": "小問題", "suggestion": ""}
    ]
