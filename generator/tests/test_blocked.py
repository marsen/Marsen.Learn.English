"""曾被 AI 審稿擋下的意見要人確認才放行（#309 AC-4～7）。不呼叫 AI。
看整段流程的輸出：uv run pytest -q -s tests/test_blocked.py -k full_flow"""
import json
import shlex
import shutil

import pytest

from src import orchestrator
from src.content import load_content
from src.core.meta import drop_blocked, load_meta, record_over_limit
from src.core.report import build_report, to_markdown
from src.steps.answer_fix import Fixed

from .test_ai_review import assemble, ok_response
from .test_auto import cli
from .test_run import qgen, stamped_fixture

OLD = {"question_id": "q08", "category": "ambiguity", "severity": "warn", "message": "A student who writes 'books' would be marked wrong.", "suggestion": "Accept 'books'."}
NEW = {"question_id": "q02", "category": "consistency", "severity": "block", "message": "The house number changes later.", "suggestion": ""}
RULED = {"question_id": "q03", "category": "ambiguity", "severity": "warn", "message": "'the Wittersham Road' is also possible.", "suggestion": ""}
OTHER = {"question_id": "q08", "category": "naturalness", "severity": "info", "message": "Slightly stiff.", "suggestion": ""}


def reviewed(d, *findings):
    return {**ok_response(d), "findings": list(findings)}


def review(d, tmp_path, *findings):
    """套用一份手寫的審稿回覆。"""
    assert assemble(d, tmp_path, reviewed(d, *findings))[0] == 0


def report(d):
    return build_report(d, load_content())


def records(d):
    return load_meta(d).get("review_blocked")


def unrecorded(tmp_path):
    """還沒錄音的題組：擋下後會自動處理。"""
    d = stamped_fixture(tmp_path)
    shutil.rmtree(d / "audio")
    return d


# ---- 記下來 ----

def test_blocked_findings_are_recorded_once_until_released(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OTHER)
    assert records(d) is None                                    # 沒有被擋的意見就不建這個鍵
    review(d, tmp_path, OLD, OLD, OTHER)
    review(d, tmp_path, OLD, OTHER)                              # 同一條再報：不重複記
    (x,) = records(d)
    assert {k: x[k] for k in OLD} == OLD and x["at"] and x["review"] and "released" not in x
    assert x["basis"]["plan"] and x["basis"]["script"] and x["basis"]["answer_fix"] is None


def test_the_same_reply_applied_twice_is_one_record(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, OLD)
    assert len(records(d)) == 1
    review(d, tmp_path)                                          # AC-5：內容都沒改，重審沒報也不會消失
    assert len(records(d)) == 1 and [f["question_id"] for f in report(d)["gate"]] == ["q08"]


# ---- 放行判斷和標籤 ----

@pytest.mark.parametrize("now, label", [
    ([{**OLD, "severity": "info"}], "降級（warn → info）"),
    ([OTHER], "改類別（ambiguity → naturalness）"),
    ([], "沒再報"),
    ([{**OTHER, "question_id": None}], "沒再報"),                 # 不針對某一題的意見不算同一題
    ([{**OLD, "message": "Worded differently."}], "這次還是擋"),
])
def test_an_old_blocker_still_blocks_whatever_the_new_review_says(tmp_path, now, label):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, *now)
    r = report(d)
    assert [x["label"] for x in r["pending"]] == [label] and r["verdict"] == "needs_human"
    code, _, err = qgen("bundle", d, "--out", tmp_path / "out")
    assert code == 1 and OLD["message"] in err and label in err and "accept" in err
    md = to_markdown(r)
    assert "## 曾被擋的意見" in md and label in md and "待人確認" in md and "擋下後內容沒改過" in md


def test_whole_talk_finding_only_matches_whole_talk(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, {**NEW, "question_id": None})
    review(d, tmp_path, {**NEW, "severity": "info"})
    assert [x["label"] for x in report(d)["pending"]] == ["沒再報"] and "整段" in to_markdown(report(d))


def test_first_block_is_marked_as_this_time_and_old_sets_have_no_section(tmp_path):
    d = stamped_fixture(tmp_path)
    assert "曾被擋的意見" not in to_markdown(report(d))
    review(d, tmp_path, OLD)
    r = report(d)
    assert r["pending"] == [] and [x["label"] for x in r["blocked"]] == ["這次擋下"] and r["gate"] == [OLD]


def test_expired_review_still_blocks_the_bundle(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OLD)
    (d / "answer_fix.json").write_text(json.dumps({"set_id": d.name, "added": [{"question_id": "q08", "accepted": ["books"]}], "findings": []}))
    r = report(d)
    assert r["verdict"] == "not_run" and r["pending"][0]["label"] == "審稿已過期，還沒重審" and r["pending"][0]["changed"] == "補過答案"
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 1
    code, out, err = qgen("accept", d, "ai_review", "--note", "看過")      # 過期也能放行，但會提醒
    assert code == 0 and "關掉 1 條" in out and "已過期" in err
    assert qgen("bundle", d, "--out", tmp_path / "out")[0] == 0


BOOKS = [{"question_id": "q08", "accepted": ["books"]}]


@pytest.mark.parametrize("before, after, fixed", [
    (None, [], False),                                           # 只是記下每條判在哪一邊，沒補答案
    (BOOKS, BOOKS, False),                                       # 之前補的還在，這次只有 findings 變
    (None, BOOKS, True),
    (BOOKS, [*BOOKS, {"question_id": "q03", "accepted": ["Wittersham Lane"]}], True),
])
def test_report_says_answers_were_added_only_when_they_were(tmp_path, before, after, fixed):
    """報告的「補過答案」只看 answer_fix.json 的 added；只有 findings 變不算（給人決定放不放行用，不能說錯）。"""
    d = stamped_fixture(tmp_path)

    def fixes(added, side):
        (d / "answer_fix.json").write_text(json.dumps({"set_id": d.name, "added": added, "findings": [{"question_id": "q02", "fix_in": side}]}))
    if before is not None:
        fixes(before, "answers")
    review(d, tmp_path, OLD)
    fixes(after, "transcript")
    review(d, tmp_path)
    (x,) = report(d)["pending"]
    assert x["changed"] == ("補過答案" if fixed else "擋下後內容沒改過")


# ---- 人工放行 ----

def test_accept_closes_everything_and_a_new_report_blocks_again(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, NEW)
    assert len(report(d)["gate"]) == 2
    code, out, err = qgen("accept", d, "ai_review", "--note", "聽過錄音，沒問題")
    assert code == 0 and "關掉 2 條" in out and err == ""
    assert [x["released"]["note"] for x in records(d)] == ["聽過錄音，沒問題"] * 2
    assert report(d)["gate"] == [] and "聽過錄音，沒問題" in to_markdown(report(d))
    review(d, tmp_path, OTHER)
    assert report(d)["gate"] == []                               # 放行過的不會再回來
    review(d, tmp_path, OLD)
    assert len(records(d)) == 3 and [x["question_id"] for x in report(d)["gate"]] == ["q08"]     # 再報就是新的一筆


def strip_times(x):
    if isinstance(x, dict):
        return {k: strip_times(v) for k, v in x.items() if k != "at"}
    return [strip_times(v) for v in x] if isinstance(x, list) else x


def test_set_json_is_the_same_as_without_old_blockers(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OTHER)
    assert qgen("bundle", d, "--out", tmp_path / "plain")[0] == 0
    review(d, tmp_path, OLD)
    review(d, tmp_path, OTHER)
    assert qgen("accept", d, "ai_review", "--note", "ok")[0] == 0
    assert qgen("bundle", d, "--out", tmp_path / "after")[0] == 0
    plain, after = (strip_times(json.loads((tmp_path / x / d.name / "set.json").read_text())) for x in ("plain", "after"))
    assert plain == after and after["provenance"]["ai_review"]["verdict"] == "pass"


# ---- run：停下來等人，不花 AI 額度去修舊的 ----

@pytest.fixture
def no_ai(monkeypatch):
    for name in ("fix_answers", "locate_choice", "run_stages"):
        monkeypatch.setattr(orchestrator, name, lambda *a, _n=name, **k: pytest.fail(f"不該呼叫 {_n}"))


@pytest.mark.parametrize("choice", [False, True])
@pytest.mark.parametrize("flags", [{"text": "claude"}, {"text": "claude", "review-rewritten": True}, {}])
def test_only_old_blockers_left_stops_without_any_ai(tmp_path, monkeypatch, no_ai, choice, flags):
    monkeypatch.setattr(orchestrator, "_is_choice_set", lambda d: choice)
    d = unrecorded(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, OTHER)
    lines = []
    assert orchestrator._review_gate(d, load_content(), flags, lines.append) == 1
    text = "\n".join(lines)
    assert "曾被擋的 1 條等你確認" in text and "自動處理後" not in text
    assert "[ambiguity／warn] q08" in text and OLD["message"] in text and "改類別" in text
    assert "review-report.md" in text and f"accept {d} ai_review" in text and "再跑同一行 run" in text
    assert "## 曾被擋的意見" in (d / "review-report.md").read_text(encoding="utf-8")
    assert not (d / "events.jsonl").exists() or "review_redo" not in (d / "events.jsonl").read_text()


def fake_fix(monkeypatch, ruled=(), seen=None):
    def fix(d, gate, flags, out, add=True, can_rewrite=True, extra=(), add_extra=True):
        if seen is not None:
            seen.extend(gate)
        return Fixed([f for f in gate if f not in ruled], [{"finding": f, "forms": ["the Wittersham Road"], "limit": 2} for f in gate if f in ruled], [], set())
    monkeypatch.setattr(orchestrator, "fix_answers", fix)


def test_only_this_reviews_problems_are_fixed_and_the_stop_lists_both(tmp_path, monkeypatch):
    seen, lines = [], []
    fake_fix(monkeypatch, seen=seen)
    d = unrecorded(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, NEW)
    assert orchestrator._review_gate(d, load_content(), {"text": "claude", "review-rewritten": True}, lines.append) == 1
    assert seen == [NEW]
    new, old = "\n".join(lines).split("另外，更早被擋的 1 條也等你確認")
    assert NEW["message"] in new and "這次擋下" in new and OLD["message"] not in new
    assert OLD["message"] in old and "沒再報" in old and "accept" in old


def write(tmp_path, name, body):
    (tmp_path / f"{name}.json").write_text(json.dumps(body))
    return tmp_path / f"{name}.json"


def stop_accept_continue(d, fake, *run):
    """跑到停下 → 確認審稿沒過期 → accept → 同一行 run 往下走，不再叫 AI 審稿。回傳停下時的輸出。"""
    code, _, stopped = cli(*run)
    assert code == 1 and "自動處理後 AI 審稿還是有問題" in stopped
    md = (d / "review-report.md").read_text(encoding="utf-8")
    assert "審稿已過期" not in md and "**結論：有疑慮**" in md and "→ 這次擋下" in md
    n = len(fake.calls())
    code, _, err = cli("accept", d, "ai_review", "--note", "看過")
    assert code == 0 and "過期" not in err
    code, _, err = cli(*run)
    assert code == 0 and "ai_review 略過" in err and "▶ review_filter" in err and len(fake.calls()) == n
    return stopped


def test_still_blocked_after_the_answers_were_fixed_can_be_accepted(tmp_path, fake):
    """補過答案，重審換句話又擋、這次判在對話：停下前不再動 answer_fix.json，審稿不過期。"""
    d = unrecorded(tmp_path)
    again = {**OLD, "message": "Reworded: 'books' alone also fits."}
    fake.queue(write(tmp_path, "a", reviewed(d, OLD)), write(tmp_path, "b", {"fixes": [{"problem": 1, "fix_in": "answers", "add": ["books"]}]}),
               write(tmp_path, "c", reviewed(d, again)), write(tmp_path, "d", {"fixes": [{"problem": 1, "fix_in": "transcript"}]}))
    stopped = stop_accept_continue(d, fake, "run", d, "--text", "claude", "--until", "review_filter")
    now, old = stopped.split("另外，更早被擋的 1 條也等你確認")     # 換句話再報：標題不能說「沒再擋」
    assert again["message"] in now and "這次擋下" in now
    assert OLD["message"] in old and "→ 這次還是擋" in old and "沒再擋" not in stopped


def test_still_blocked_after_the_talk_was_rewritten_can_be_accepted(tmp_path, fake):
    """重寫過對話，換另一題被擋（一題能補、一題是對話問題）：停下、accept、往下走。
    範例題組的稿子過不了現在的驗證，不能真的重寫一次，所以直接從「重寫完、重審好」開始。"""
    d = unrecorded(tmp_path)
    review(d, tmp_path, NEW)
    write(d, "answer_fix", {"set_id": d.name, "added": [], "findings": [{"question_id": "q02", "fix_in": "transcript"}]})     # 重寫那一輪留下的
    review(d, tmp_path, OLD, {**OLD, "question_id": "q03", "message": "Two road names fit."})
    fake.queue(write(tmp_path, "t", {"fixes": [{"problem": 1, "fix_in": "answers", "add": ["books"]}, {"problem": 2, "fix_in": "transcript"}]}))
    lines = []
    assert orchestrator._review_gate(d, load_content(), {"text": "claude", "review-rewritten": True}, lines.append) == 1
    text = "\n".join(lines)
    assert "q08 可以補：books" in text and "補上" not in text and "q02" in text.split("更早被擋的 1 條也等你確認")[1]
    assert "審稿已過期" not in (d / "review-report.md").read_text(encoding="utf-8")
    n = len(fake.calls())
    code, _, err = cli("accept", d, "ai_review", "--note", "看過")
    assert code == 0 and "過期" not in err
    code, _, err = cli("run", d, "--text", "claude", "--until", "review_filter")
    assert code == 0 and "ai_review 略過" in err and len(fake.calls()) == n


def test_running_again_stops_before_the_recording(tmp_path, fake):
    fake.queue("FAIL")
    d = unrecorded(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path)
    code, _, err = cli("run", d, "--text", "claude", "--out", tmp_path / "out")
    assert code == 1 and "ai_review 卡住" in err and "曾被擋的 1 條意見還沒有人確認" in err
    assert OLD["message"] in err and "沒再報" in err and "accept" in err and "▶" not in err
    assert fake.calls() == [] and not (d / "audio").exists()


# ---- 照規則不收（超字數）不算曾被擋 ----

def test_only_over_limit_goes_on_and_leaves_no_record(tmp_path, monkeypatch):
    fake_fix(monkeypatch, ruled=[RULED])
    d = unrecorded(tmp_path)
    review(d, tmp_path, RULED)
    assert orchestrator._review_gate(d, load_content(), {"text": "claude"}, lambda m: None) == 0
    assert records(d) is None and report(d)["gate"] == []


def test_over_limit_mixed_with_others_leaves_only_the_others(tmp_path, monkeypatch):
    fake_fix(monkeypatch, ruled=[RULED])
    d = unrecorded(tmp_path)
    review(d, tmp_path, RULED, NEW)
    assert orchestrator._review_gate(d, load_content(), {"text": "claude", "review-rewritten": True}, lambda m: None) == 1
    assert [x["question_id"] for x in records(d)] == ["q02"]


def test_over_limit_with_an_older_blocker_still_waits(tmp_path, monkeypatch):
    fake_fix(monkeypatch, ruled=[RULED])
    d = unrecorded(tmp_path)
    review(d, tmp_path, OLD)
    review(d, tmp_path, RULED)
    lines = []
    assert orchestrator._review_gate(d, load_content(), {"text": "claude"}, lines.append) == 1
    assert [x["question_id"] for x in records(d)] == ["q08"] and "曾被擋的 1 條等你確認" in "\n".join(lines)
    assert [x["question_id"] for x in load_meta(d)["stages"]["ai_review"]["over_limit"]] == ["q03"]


def test_an_older_blocker_ruled_over_limit_only_now_is_kept(tmp_path):
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, RULED)
    review(d, tmp_path, RULED, OTHER)
    record_over_limit(d, [{**RULED, "forms": ["the Wittersham Road"], "limit": 2}])
    assert [x["label"] for x in report(d)["pending"]] == ["照規則不收（建議的寫法超過字數上限）"]
    drop_blocked(d, [RULED])
    assert len(records(d)) == 1


# ---- 舊題組 ----

def test_old_sets_without_records_behave_as_before(tmp_path, fake):
    """meta.json 沒有 review_blocked：有會擋的意見時，再跑 run 照舊略過 ai_review、到打包才擋。"""
    fake.queue("FAIL")
    d = stamped_fixture(tmp_path)
    review(d, tmp_path, OLD)
    meta = load_meta(d)
    meta.pop("review_blocked")
    (d / "meta.json").write_text(json.dumps(meta))
    code, _, err = cli("run", d, "--text", "claude", "--out", tmp_path / "out")
    assert code == 1 and "ai_review 略過" in err and "AI 審稿擋下：[ambiguity] q08 " in err and "曾被擋" not in err
    assert "review_blocked" not in load_meta(d) and fake.calls() == []


# ---- 整段流程（給人看輸出：-s -k full_flow）----

def test_full_flow_block_fix_wait_accept_bundle(tmp_path, fake):
    """審稿擋下 → 自動補答案 → 重審沒再報 → 停下等人 → 再跑還是停 → 打包被擋 → accept → 同一行 run 走到打包。"""
    def step(title, *args):
        code, out, err = cli(*args)
        shown = f"\n===== {title}\n$ python -m src {shlex.join(map(str, args))}\n{(err + out).rstrip()}\n（結束碼 {code}）"
        print(shown.replace(str(tmp_path.resolve()), "<暫存>").replace(str(tmp_path), "<暫存>"))     # 只縮短印出來的路徑
        return code, err + out

    d = stamped_fixture(tmp_path, "s1-demo-0001")
    audio = tmp_path / "audio"
    shutil.move(d / "audio", audio)                              # 先當作還沒錄音；已錄音的題組被擋時不會自動補答案（#375）
    for name, body in (("first", reviewed(d, OLD)), ("second", reviewed(d)),
                       ("fix", {"fixes": [{"problem": 1, "fix_in": "answers", "add": ["books"]}]})):
        (tmp_path / f"{name}.json").write_text(json.dumps(body))
    fake.queue(tmp_path / "first.json", tmp_path / "fix.json", tmp_path / "second.json")
    out_dir = tmp_path / "out"
    run = ("run", d, "--text", "claude", "--out", out_dir)

    code, text = step("1. 審稿擋下 → 自動補答案 → 重審沒再報：要停下來等你，不能自己錄音打包", *run)
    assert code == 1 and "補上：books" in text and "曾被擋的 1 條等你確認" in text and "沒再報" in text
    assert len(fake.calls()) == 3
    code, text = step("2. 沒確認就再跑同一行：還是停在 ai_review，不花 AI 額度", *run)
    assert code == 1 and "ai_review 卡住" in text and len(fake.calls()) == 3
    shutil.move(audio, d / "audio")
    print("\n（測試把假錄音放回去，免得打包先因為沒有錄音失敗）")
    code, text = step("3. 直接打包：被擋", "bundle", d, "--out", out_dir)
    assert code == 1 and "不能打包" in text and "沒再報" in text and not out_dir.exists()
    md = (d / "review-report.md").read_text(encoding="utf-8")
    section = "## 曾被擋的意見" + md.split("## 曾被擋的意見")[1].split("\n\n")[0]
    print(f"\n===== review-report.md 裡的這一節\n{section}")
    assert "待人確認" in section and "補過答案" in section
    code, text = step("4. 你看過覺得沒問題：放行", "accept", d, "ai_review", "--note", "books 已補進答案，沒問題")
    assert code == 0 and "關掉 1 條" in text
    code, text = step("5. 再跑同一行 run：接著走到打包", *run)
    assert code == 0 and "ai_review 略過" in text and (out_dir / d.name / "set.json").exists()
    assert len(fake.calls()) == 3                                # 前面做過的都不重做
