"""AI 審稿（B 級自動化）：報告收齊示警、放行由程式判定、AI 放行誠實標示 kind: ai。"""
import json

import pytest

from src.content import load_content
from src.core.report import build_report, collect_warnings, gate_findings, judge, to_markdown, write_report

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
    bad["findings"] = [{"question_id": "q01", "category": "naturalness", "severity": "block", "message": "不自然", "suggestion": ""}]
    assert assemble(d, tmp_path, bad)[0] == 0
    assert build_report(d, content)["verdict"] == "needs_human"
    # 其他類別的疑慮照樣打包，結論帶走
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


def with_blind_warning(tmp_path):
    """讓盲答在第一題寫錯、還列了備選，製造 B1／B2 示警。"""
    d = stamped_fixture(tmp_path)
    check = json.loads((d / "check.json").read_text(encoding="utf-8"))
    check["answers"][0].update(answer="zzz", alternatives=["yyy"])
    (d / "check.json").write_text(json.dumps(check), encoding="utf-8")
    return d


def test_bundle_warnings_are_english_but_report_stays_chinese(tmp_path):
    d = with_blind_warning(tmp_path)
    ws = collect_warnings(d, load_content())
    assert ws, "fixture 要有示警才測得到"
    assert all(w["message_en"] for w in ws)
    real = ok_response(d)
    real["warning_resolutions"] = [{**r, "ruling": "problem"} for r in real["warning_resolutions"]]
    assert assemble(d, tmp_path, real)[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0
    prov = json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    # 給網站上的老師看的是英文
    assert [w["message"] for w in prov["warnings"]] == [w["message_en"] for w in ws]
    assert not any("一" <= ch <= "鿿" for w in prov["warnings"] for ch in w["message"])
    # 給出題的人看的審稿報告維持中文
    md = to_markdown(build_report(d, load_content()))
    assert ws[0]["message"] in md


def test_ai_review_prompt_asks_for_english_and_shows_english_warnings(tmp_path):
    from src.core.jsonio import read_json
    from src.steps.ai_review import build_ai_review_prompt
    d = with_blind_warning(tmp_path)
    prompt = build_ai_review_prompt(lambda name: read_json(d / name), load_content(), d)
    assert "in English" in prompt
    ws = collect_warnings(d, load_content())
    assert ws
    for w in ws:
        assert w["message_en"] in prompt


def test_blind_warnings_have_english_messages():
    from src.steps.blind_compare import compare_blind
    plan = {"answers": [
        {"question_id": "q01", "answer": "Thursday", "accepted": [], "answer_policy": "exact_word", "trap": "self_correction"},
        {"question_id": "q02", "answer": "14", "accepted": [], "answer_policy": "digits_only", "trap": "none"},
    ]}
    check = {"answers": [{"question_id": "q01", "answer": "Tuesday", "alternatives": ["Monday"], "confidence": "low"}]}
    issues = compare_blind(plan, check)["issues"]
    assert {i["rule"] for i in issues} == {"B1", "B2", "B3"}
    for i in issues:
        assert i["message_en"] and not any("一" <= ch <= "鿿" for ch in i["message_en"])


def finding(category="ambiguity", severity="warn"):
    return {"question_id": "q01", "category": category, "severity": severity, "message": "答案不唯一", "suggestion": ""}


@pytest.mark.parametrize("category, severity, stops", [
    ("ambiguity", "warn", True), ("consistency", "block", True),
    ("ambiguity", "info", False), ("naturalness", "warn", False), ("trap", "block", False), ("difficulty", "warn", False),
])
def test_gate_only_stops_answer_and_dialogue_problems(category, severity, stops):
    assert bool(gate_findings({"findings": [finding(category, severity)]})) is stops


def test_gate_without_review_stops_nothing():
    assert gate_findings(None) == []


def test_gate_blocks_bundle_until_released_and_new_review_resets_it(tmp_path):
    d = stamped_fixture(tmp_path)
    bad = {**ok_response(d), "findings": [finding()]}
    assert assemble(d, tmp_path, bad)[0] == 0
    code, _, err = qgen("bundle", d, "--out", tmp_path / "o1")
    assert code != 0 and "不能打包" in err and "accept" in err
    assert qgen("accept", d, "ai_review", "--note", "人工看過，沒問題")[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "o2")[0] == 0
    meta = json.loads((d / "meta.json").read_text())
    assert meta["stages"]["ai_review"]["edits"][-1]["note"] == "人工看過，沒問題"
    assert assemble(d, tmp_path, {**bad, "summary": "重新審稿"})[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "o3")[0] != 0


def test_over_limit_ruling_lets_bundle_through_until_the_next_review(tmp_path):
    """#309：照規則不收的意見（建議的寫法只因為超字數不能補）不擋打包；只算這次審稿，重新審稿就失效。"""
    from src.core.meta import record_over_limit
    d = stamped_fixture(tmp_path)
    bad = {**ok_response(d), "findings": [finding(), {**finding("consistency"), "question_id": "q02"}]}
    assert assemble(d, tmp_path, bad)[0] == 0
    record_over_limit(d, [{"question_id": "q01", "category": "ambiguity", "message": "答案不唯一", "forms": ["the far end hotel"], "limit": 2}])
    report = build_report(d, load_content())
    assert [f["question_id"] for f in report["gate"]] == ["q02"]          # 只排除照規則不收的那一條
    assert "照規則不收" in to_markdown(report) and "the far end hotel" in to_markdown(report)
    assert qgen("accept", d, "ai_review", "--note", "q02 看過")[0] == 0      # 曾被擋的 q02 要人確認才關（#309 AC-4）
    assert assemble(d, tmp_path, {**bad, "findings": [finding()]})[0] == 0
    record_over_limit(d, [{"question_id": "q01", "category": "ambiguity", "message": "答案不唯一", "forms": ["the far end hotel"], "limit": 2}])
    assert qgen("bundle", d, "--out", tmp_path / "o1")[0] == 0
    assert assemble(d, tmp_path, {**bad, "findings": [finding()], "summary": "重新審稿"})[0] == 0
    assert build_report(d, load_content())["gate"] and qgen("bundle", d, "--out", tmp_path / "o2")[0] != 0


def test_ai_review_never_sees_forms_over_the_word_limit(tmp_path):
    """#309：給審稿看的答案清單跟打包的一樣，超字數的寫法不列，提示也寫明字數由程式管。"""
    from src.core.jsonio import read_json
    from src.steps.ai_review import build_ai_review_prompt
    d = stamped_fixture(tmp_path)
    plan = read_json(d / "plan.json")
    a = next(x for x in plan["answers"] if x["answer_policy"] == "exact_word")
    a["accepted"] = [*a.get("accepted", []), "near the old bus shelter"]
    (d / "plan.json").write_text(json.dumps(plan))
    prompt = build_ai_review_prompt(lambda name: read_json(d / name), load_content(), d)
    assert "near the old bus shelter" not in prompt and "do not report it" in prompt


def test_bundle_leaves_out_warnings_the_ai_ruled_false_alarms(tmp_path):
    """一般打包（不是回填）：AI 裁決為誤報（ok）的程式示警不進 set.json，只留在 review-report.md（#278）。"""
    d = with_blind_warning(tmp_path)
    ws = collect_warnings(d, load_content())
    assert len(ws) >= 2, "fixture 要有兩則以上示警，才分得出誤報和真問題"
    resp = ok_response(d)
    false_alarm, *real = [w["id"] for w in ws]
    resp["warning_resolutions"] = [{**r, "ruling": "ok" if r["id"] == false_alarm else "problem"} for r in resp["warning_resolutions"]]
    assert assemble(d, tmp_path, resp)[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0
    prov = json.loads((tmp_path / "out" / d.name / "set.json").read_text())["provenance"]
    assert [w["id"] for w in prov["warnings"]] == real
    assert all(w["ai_ruling"] == "problem" for w in prov["warnings"])
    # 誤報留在本機的審稿報告
    assert ws[0]["message"] in to_markdown(build_report(d, load_content()))
