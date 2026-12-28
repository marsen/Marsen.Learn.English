"""topic-usage（#317）：反查主題被哪些題組、完整考卷用到；主題檔改過後標出不一致、印重產指令。只讀。
主題一律用傳進去的改過的副本（或改題組自己的快照，模擬「主題檔在抽題之後改過」），不動 content/topics/。"""
import copy
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src.cli import main
from src.content import load_content
from src.core.artifact import hash_of
from src.core.locale import cast_for_topic
from src.core.meta import check_chain, load_meta, read_set
from src.core.choice import is_choice
from src.runner import run_step
from src.steps import step_by_name
from src.exam import exam_id_of
from src.steps.plan import assemble_plan
from src.steps.validate import skeleton_topic_problems
from src.topic_usage import all_topics, compare_set, exam_commands, field_changes, find_exams, find_sets, overview, resolve_roots, usage

from .test_run import FIX, plan_response, stamp_ready, stamped_fixture, without_ai_notes

ROOT = Path(__file__).resolve().parent.parent
TOPICS = all_topics(load_content())


def topic(tid, topics=TOPICS):
    return next(t for t in topics if t["id"] == tid)


def edited(tid, fn):
    """目前主題清單的副本，tid 那個主題套用 fn（就地改）。"""
    topics = copy.deepcopy(TOPICS)
    fn(topic(tid, topics))
    return topics


def without(tid):
    return [t for t in copy.deepcopy(TOPICS) if t["id"] != tid]


def qgen(*args, results=None):
    env = os.environ.copy()
    env.pop("QG_RESULTS", None)
    if results:
        env["QG_RESULTS"] = str(results)
    p = subprocess.run([sys.executable, "-m", "src", *map(str, args)], cwd=ROOT, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout, p.stderr


def s1_set(root, name="s1-library-0001", cast=True):
    """Section 1 的完整題組（library-card、情境 student、有 plan、稿子、假錄音），補上快照。
    cast=True 照目前的主題補上選角（Host 英國口音）；False 是沒有選角的舊題組。"""
    d = Path(root) / "sets" / name
    shutil.copytree(FIX / "set-sample", d)
    if cast:
        f = d / "skeleton.json"
        sk = json.loads(f.read_text())
        sk["cast"], sk["locale"] = cast_for_topic(sk, topic("library-card"), load_content()["voices"])
        f.write_text(json.dumps(sk, ensure_ascii=False))
    stamp_ready(d, load_content())
    assert main(["snapshot", str(d)]) == 0
    return d


def drawn(root, name, tid, seed=7, variant=None):
    """抽一套（有選角、有快照，還沒有 plan）。Section 4 照 #405 以前的做法抽（筆記表取自主題檔）；AI 寫筆記表的在 test_notes.py。"""
    d = Path(root) / "sets" / name
    flags = {"seed": str(seed), "topic": tid, "out": str(d), **({"variant": variant} if variant else {})}
    assert run_step(step_by_name("draw"), {"args": [], "flags": flags, "content": without_ai_notes(load_content())}) == 0
    return d


def with_plan(d):
    """給抽好的題組補一份假的 plan.json（不經過 AI），比對才算得到 plan 以下的步驟。"""
    sk = json.loads((Path(d) / "skeleton.json").read_text())
    if is_choice(sk["slots"]):
        choice = [s["question_id"] for s in sk["slots"] if s["type"] == "choice"]
        items = [s["question_id"] for s in sk["slots"] if s["type"] == "matching"]
        values = {"scenario": {}, "choice": [{"question_id": q, "stem": f"Stem {q}?", "options": {"A": f"a {q}", "B": f"b {q}", "C": f"c {q}"}, "answer": "A"} for q in choice],
                  "matching": {"question": "Which?", "options": {k: f"option {k}" for k in "ABCDEFG"},
                               "items": [{"question_id": q, "text": f"item {q}", "answer": "ABCDEFG"[i]} for i, q in enumerate(items)]}}
    else:
        values = plan_response(Path(d))
    write_json(Path(d) / "plan.json", assemble_plan(sk, values, Path(d).name))
    return d


def edit_snapshot(d, fn):
    """改題組自己的快照：等於「抽題之後主題檔改過」（快照是舊的、主題檔是新的）。"""
    f = Path(d) / "content.json"
    snap = json.loads(f.read_text(encoding="utf-8"))
    fn(snap["topic"])
    f.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    m = Path(d) / "meta.json"                                       # 抽題當時登記的主題指紋，也是舊主題的
    meta = json.loads(m.read_text(encoding="utf-8"))
    meta["inputs"]["topic"] = hash_of(snap["topic"])
    m.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def chosen(d):
    return {s["field_id"] for s in json.loads((Path(d) / "skeleton.json").read_text())["slots"]}


def variant_of(t, vid):
    return next(v for v in t["variants"] if v["id"] == vid)


def row_of(t, field_id):
    return next(r for r in t["form"]["rows"] if r.get("field_id") == field_id)


# ---------------------------------------------------------------- T1 骨架對主題（validate V13 抽出來的共用函式）

SK = {"variant": "student", "slots": [
    {"question_id": "q01", "field_id": "family_name", "type": "name_spelled", "trap": "spelling", "answer_policy": "exact_word", "max_words": 2},
    {"question_id": "q02", "field_id": "student_number", "type": "number", "trap": "none", "answer_policy": "digits_only", "max_words": 1}]}


def lib(fn=None):
    t = copy.deepcopy(topic("library-card"))
    for f in t["fields_pool"]:
        if f["field_id"] == "family_name":
            f.update(type="name_spelled", allowed_traps=["spelling", "none"], answer_policy="exact_word", max_words=2)
        if f["field_id"] == "student_number":
            f.update(type="number", allowed_traps=["none"], answer_policy="digits_only", max_words=1)
    if fn:
        fn(t)
    return t


def pool(t, fid):
    return next(f for f in t["fields_pool"] if f["field_id"] == fid)


def test_skeleton_matching_its_topic_has_no_problems():
    assert skeleton_topic_problems(SK, lib()) == []


def test_skeleton_field_removed_from_pool():
    t = lib(lambda t: t["fields_pool"].remove(pool(t, "family_name")))
    assert skeleton_topic_problems(SK, t) == [("骨架的欄位 family_name 不在主題欄位池", "q01")]


def test_skeleton_trap_no_longer_allowed():
    t = lib(lambda t: pool(t, "family_name").update(allowed_traps=["none"]))
    assert skeleton_topic_problems(SK, t) == [("欄位 family_name 不允許陷阱 spelling", "q01")]


def test_skeleton_field_not_in_this_variant():
    t = lib(lambda t: pool(t, "student_number").update(only_variants=["resident"]))
    assert skeleton_topic_problems(SK, t) == [("欄位 student_number 不屬於情境 student", "q02")]


def test_skeleton_field_type_changed():
    t = lib(lambda t: pool(t, "student_number").update(type="word"))
    assert skeleton_topic_problems(SK, t) == [("骨架 q02 的 type 與主題欄位不一致", "q02")]


# ---------------------------------------------------------------- T2 找題組與完整考卷

def write_json(f, obj):
    Path(f).parent.mkdir(parents=True, exist_ok=True)
    Path(f).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def two_roots(tmp_path):
    """位置 a：S1 題組有打包；位置 b：S2 題組只在完整考卷裡，考卷的 set_dir 指到不存在的路徑（worktree 刪了），另有一份只有成品的考卷。"""
    a, b = tmp_path / "a" / "results", tmp_path / "b"
    s1 = s1_set(a)
    write_json(a / "out" / s1.name / "set.json", {"set_id": s1.name})
    s2 = drawn(b / "results", "s2-volunteer-0001", "volunteer-programme", variant="welcome-evening")
    write_json(b / "results" / "exams" / "exam-x" / "exam.json", {"set_id": "exam-x", "sections": [
        {"section": 1, "set_dir": str(s1)},
        {"section": 2, "set_dir": "/nowhere/qg-gone/results/sets/s2-volunteer-0001"}]})
    write_json(b / "results" / "out" / "exams" / "exam-x" / "set.json", {"title": "T", "sections": [
        {"ielts_section": 1, "source_set_id": s1.name, "topic": "library-card", "title": "Library"},
        {"ielts_section": 2, "source_set_id": "s2-volunteer-0001", "topic": "volunteer-programme", "title": "Volunteer"}]})
    write_json(b / "results" / "out" / "exams" / "only-product" / "set.json", {"title": "P", "sections": [
        {"ielts_section": 2, "source_set_id": "s2-volunteer-0001", "topic": "volunteer-programme", "title": "Volunteer"},
        {"ielts_section": 3, "source_set_id": "s3-gone-0001", "topic": "study-spaces-project", "title": "Study"}]})
    return a, b, s1, s2


def test_roots_accept_results_or_checkout_and_drop_duplicates(tmp_path):
    a, b, _, _ = two_roots(tmp_path)
    assert resolve_roots([a, b, b / "results", a]) == [a.resolve(), (b / "results").resolve()]


def test_roots_reject_a_folder_that_is_not_results(tmp_path):
    from src.errors import StepError
    with pytest.raises(StepError) as e:
        resolve_roots([tmp_path])
    assert e.value.exit_code == 2


def test_find_sets_ignores_backup_folders(tmp_path):
    a, _, s1, _ = two_roots(tmp_path)
    shutil.copytree(s1, a / "sets-backup-20261115" / s1.name)
    assert find_sets(a) == [s1]


def test_find_exams_from_manifest_and_from_product_only(tmp_path):
    _, b, s1, s2 = two_roots(tmp_path)
    exams = {e["exam_id"]: e for e in find_exams(b / "results")}
    x = exams["exam-x"]
    assert x["manifest"] and x["path"] and x["composed_at"]
    assert [(s["section"], s["set_path"], s["topic"]) for s in x["sections"]] == [
        (1, str(s1), "library-card"),                       # set_dir 還在：用它
        (2, str(s2), "volunteer-programme")]                # set_dir 不在了：同位置的 sets/<資料夾名>
    p = exams["only-product"]
    assert p["manifest"] is None
    assert [(s["section"], s["set_path"], s["topic"]) for s in p["sections"]] == [
        (2, str(s2), "volunteer-programme"), (3, None, "study-spaces-project")]   # 找不到題組：主題照成品


def test_usage_lists_sets_with_variant_date_progress_and_bundle(tmp_path):
    a, b, s1, s2 = two_roots(tmp_path)
    u = usage("library-card", resolve_roots([a, b]), TOPICS)
    ra, rb = u["roots"]
    [s] = ra["sets"]
    assert (s["set_id"], s["variant"], s["section"]) == (s1.name, "student", 1)
    assert s["created_at"] and s["progress"] == "blind_passed"
    assert s["bundle"]["kind"] == "single" and s["bundle"]["path"] and s["bundle"]["older_than_set"] is False
    assert rb["sets"] == [] and [e["exam_id"] for e in rb["exams"]] == ["exam-x"]
    u2 = usage("volunteer-programme", resolve_roots([b]), TOPICS)
    [v] = u2["roots"][0]["sets"]
    assert v["bundle"] == {"kind": "exam_only"} and v["progress"] == "drawn"
    assert {e["exam_id"] for e in u2["roots"][0]["exams"]} == {"exam-x", "only-product"}


def test_bundle_older_than_the_set_is_flagged(tmp_path):
    a, _, s1, _ = two_roots(tmp_path)
    old = 1_000_000_000
    os.utime(a / "out" / s1.name / "set.json", (old, old))
    [s] = usage("library-card", [a], TOPICS)["roots"][0]["sets"]
    assert s["bundle"]["older_than_set"] is True


def test_exam_without_product_is_not_composed(tmp_path):
    _, b, _, _ = two_roots(tmp_path)
    (b / "results" / "out" / "exams" / "exam-x" / "set.json").unlink()
    e = next(e for e in usage("volunteer-programme", [b / "results"], TOPICS)["roots"][0]["exams"] if e["exam_id"] == "exam-x")
    assert e["composed"] is False and e["needs_recompose"] is True


# ---------------------------------------------------------------- T3 比對：一個欄位一條

@pytest.fixture
def lib_set(tmp_path):
    return s1_set(tmp_path / "results")


def test_untouched_topic_is_same(lib_set):
    r = compare_set(lib_set, TOPICS)
    assert r["state"] == "same" and r["fields"] == {"related": [], "unrelated": []}


def test_drawn_variant_setting_changed_means_plan(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: variant_of(t, "student").update(setting="Changed.")))
    assert (r["state"], r["redo_from"]) == ("inconsistent", "plan")
    assert r["steps_changed"] == ["plan", "script"]
    assert r["fields"]["related"] == [{"path": "variants[student].setting", "change": "changed"}]


def test_other_variant_setting_changed_does_not_affect(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: variant_of(t, "resident").update(setting="Changed.")))
    assert r["state"] == "unaffected" and r["redo_from"] is None
    assert r["fields"] == {"related": [], "unrelated": [{"path": "variants[resident].setting", "change": "changed"}]}


def test_drawn_row_template_changed_means_plan(lib_set):
    t = row_of(topic("library-card"), "pickup_day")["template"]
    r = compare_set(lib_set, edited("library-card", lambda x: row_of(x, "pickup_day").update(template=t.replace("{}", "on {}"))))
    assert (r["state"], r["redo_from"]) == ("inconsistent", "plan") and "paper" in r["steps_changed"]
    assert r["fields"]["related"] == [{"path": "form.rows[pickup_day].template", "change": "changed"}]


def test_row_not_drawn_changed_does_not_affect(lib_set):
    assert "occupation" not in chosen(lib_set)
    r = compare_set(lib_set, edited("library-card", lambda x: row_of(x, "occupation").update(template="Works as {}.")))
    assert r["state"] == "unaffected"
    assert r["fields"]["unrelated"] == [{"path": "form.rows[occupation].template", "change": "changed"}]


def test_printed_row_is_related(lib_set):
    def fn(t):
        next(r for r in t["form"]["rows"] if "printed" in r)["printed"] = "Changed"
    r = compare_set(lib_set, edited("library-card", fn))
    assert r["state"] == "inconsistent" and r["redo_from"] == "plan"
    assert r["fields"]["related"] == [{"path": "form.rows[Application type].printed", "change": "changed"}]


def test_section_style_follows_the_rows_of_that_section(tmp_path):
    d = drawn(tmp_path / "results", "s4-memory-0001", "memory-sleep", variant="undergraduate")

    def styles(t):
        t["form"]["section_styles"]["Early ideas"] = "paragraph"             # 這套（undergraduate）的段落
        t["form"]["section_styles"]["Memory in later life"] = "paragraph"    # 只有 ageing 有的段落
    r = compare_set(d, edited("memory-sleep", styles))
    assert r["fields"] == {"related": [{"path": "form.section_styles.Early ideas", "change": "changed"}],
                           "unrelated": [{"path": "form.section_styles.Memory in later life", "change": "changed"}]}
    assert r["redo_from"] == "paper"                                         # 分段樣式只有題目卷讀


def test_drawn_field_removed_means_redraw(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: t["fields_pool"].remove(pool(t, "branch"))))
    assert (r["state"], r["redo_from"]) == ("inconsistent", "skeleton")
    assert "骨架的欄位 branch 不在主題欄位池" in r["reasons"]
    assert {"path": "fields_pool[branch]", "change": "removed"} in r["fields"]["related"]


def test_whole_fields_pool_removed_means_redraw(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: t.pop("fields_pool")))
    assert (r["state"], r["redo_from"]) == ("inconsistent", "skeleton") and "主題檔沒有欄位池（fields_pool）" in r["reasons"]


def test_drawn_field_trap_no_longer_allowed_means_redraw(lib_set):
    slot = next(s for s in json.loads((lib_set / "skeleton.json").read_text())["slots"] if s["field_id"] == "branch")
    r = compare_set(lib_set, edited("library-card", lambda t: pool(t, "branch")["allowed_traps"].remove(slot["trap"])))
    assert r["redo_from"] == "skeleton" and f"欄位 branch 不允許陷阱 {slot['trap']}" in r["reasons"]


def test_problem_the_snapshot_already_had_is_not_counted(lib_set):
    """fixture 的 date_of_birth 抽到 similar_numbers，目前主題已經不允許（#260 之前抽的）；快照也照現在的主題補，所以兩邊一樣，不算這次改的。"""
    assert "similar_numbers" not in pool(topic("library-card"), "date_of_birth")["allowed_traps"]
    assert compare_set(lib_set, TOPICS)["state"] == "same"


def test_new_max_value_with_answer_inside_does_not_affect(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: pool(t, "house_number").update(max_value=99)))     # 答案 52
    assert r["state"] == "unaffected"
    assert r["fields"]["related"] == [{"path": "fields_pool[house_number].max_value", "change": "added"}]


def test_new_max_value_with_answer_too_big_means_redraw(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: pool(t, "house_number").update(max_value=12)))
    assert r["redo_from"] == "skeleton" and any("上限 12" in x for x in r["reasons"])


def test_new_max_value_without_plan_cannot_be_checked(tmp_path):
    d = drawn(tmp_path / "results", "s1-library-0001", "library-card", seed=2)      # 這個種子有抽到數字欄位
    fid = next(s["field_id"] for s in json.loads((d / "skeleton.json").read_text())["slots"] if s["type"] == "number")
    r = compare_set(d, edited("library-card", lambda t: pool(t, fid).update(max_value=12)))
    assert r["redo_from"] == "skeleton" and any("還沒有 plan" in x for x in r["reasons"])


def test_variant_deleted(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: t["variants"].remove(variant_of(t, "student"))))
    assert (r["state"], r["redo_from"]) == ("variant_deleted", "skeleton")
    assert "resident、parent" in r["reasons"][0]


def test_topic_deleted(lib_set):
    r = compare_set(lib_set, without("library-card"))
    assert r["state"] == "topic_deleted" and r["redo_from"] is None


def test_set_without_cast_skips_the_cast_check(tmp_path):
    d = s1_set(tmp_path / "results", cast=False)
    assert compare_set(d, edited("library-card", lambda t: t.update(country="US")))["state"] == "unaffected"


def test_set_without_snapshot_only_compares_fingerprint(tmp_path):
    d = stamped_fixture(tmp_path / "results" / "sets")
    r = compare_set(d, TOPICS)
    assert r["state"] == "no_snapshot" and r["fingerprint_match"] is True
    r = compare_set(d, edited("library-card", lambda t: t.update(title="x")))
    assert r["fingerprint_match"] is False and "status" in r["reasons"][0]


def test_topic_that_breaks_a_step_counts_as_affected(lib_set):
    r = compare_set(lib_set, edited("library-card", lambda t: t["form"].pop("instruction")))
    assert r["state"] == "inconsistent" and r["redo_from"] == "plan"
    assert any("算不出來" in x and "instruction" in x for x in r["reasons"])


# 國家、Host：抽的時候 Host 跟著主題的國家（GB）選英國口音

@pytest.fixture
def cast_set(tmp_path):
    d = drawn(tmp_path / "results", "s1-library-0001", "library-card", seed=11)
    sk = json.loads((d / "skeleton.json").read_text())
    assert sk["cast"]["A"]["accent"] == "en-GB" and sk["locale"] == {"country": "GB", "host": "A"}
    return d


def test_country_added_same_as_host_accent_does_not_affect(cast_set):
    edit_snapshot(cast_set, lambda t: (t.pop("country"), t.pop("host")))       # 快照是 #284 之前的主題：沒有 country、host
    r = compare_set(cast_set, TOPICS)
    assert r["state"] == "unaffected"
    assert {"path": "country", "change": "added"} in r["fields"]["related"]


def test_country_different_from_host_accent_means_recast(cast_set):
    r = compare_set(cast_set, edited("library-card", lambda t: t.update(country="US")))
    assert (r["state"], r["redo_from"]) == ("inconsistent", "cast")
    assert r["reasons"][0] == "主題寫 US，這套的 Host 是 en-GB"


def test_host_changed_means_recast(cast_set):
    r = compare_set(cast_set, edited("library-card", lambda t: t.update(host="B")))
    assert r["redo_from"] == "cast" and "主題的 Host 是 B，這套的 Host 是 A" in r["reasons"]


# 播報（Section 2、3、4）：情境 → 主題 → 預設

@pytest.fixture
def s2_set(tmp_path):
    return drawn(tmp_path / "results", "s2-volunteer-0001", "volunteer-programme", variant="welcome-evening")


def test_drawn_variant_announce_changed_means_rerecord_only(s2_set):
    r = compare_set(s2_set, edited("volunteer-programme", lambda t: variant_of(t, "welcome-evening").update(announce="You will hear X.")))
    assert (r["state"], r["redo_from"], r["steps_changed"]) == ("inconsistent", "speak", ["speak"])


def test_topic_announce_hidden_by_variant_announce_does_not_affect(s2_set):
    r = compare_set(s2_set, edited("volunteer-programme", lambda t: t.update(announce="You will hear Y.")))
    assert r["state"] == "unaffected" and r["fields"]["related"] == [{"path": "announce", "change": "changed"}]


# 一個欄位一條（風險 R2）：主題檔每個欄位都改一次；判成「不影響」的只能是預期清單裡的

def bump(key, v):
    """把一個值改掉。陷阱清單清空、only_variants 換成別的情境（拿掉其中一項可能剛好不是這套用到的）。"""
    if key == "allowed_traps":
        return []
    if key == "only_variants":
        return ["some-other-variant"]
    if isinstance(v, str):
        return v + " (changed)"
    if isinstance(v, bool):
        return not v
    if isinstance(v, (int, float)):
        return v + 1
    if isinstance(v, list):
        return v[:-1] if v else ["x"]
    return {**v, "zz": 1}


def leaves(t, d):
    """主題檔裡這套題用得到的欄位：主題層、抽到的情境、抽到的欄位、抽到的或 printed 列的每一個值。"""
    picked, vid = chosen(d), json.loads((Path(d) / "skeleton.json").read_text())["variant"]
    out = [((k,), k) for k in t if k not in ("variants", "fields_pool", "form")]
    out += [(("form", k), f"form.{k}") for k in t.get("form", {}) if k != "rows"]
    for i, v in enumerate(t["variants"]):
        if v["id"] == vid:
            out += [(("variants", i, k), f"variants[{vid}].{k}") for k in v]
    for i, f in enumerate(t.get("fields_pool", [])):
        if f["field_id"] in picked:
            out += [(("fields_pool", i, k), f"fields_pool[{f['field_id']}].{k}") for k in f]
    for i, r in enumerate(t.get("form", {}).get("rows", [])):
        if "printed" in r or r.get("field_id") in picked:
            out += [(("form", "rows", i, k), f"form.rows[{r.get('field_id') or r['label']}].{k}") for k in r]
    return out


def mutate(t, path):
    x = t
    for k in path[:-1]:
        x = x[k]
    x[path[-1]] = bump(path[-1], x[path[-1]])


# 改了也不影響這套的欄位，每一項都要說得出為什麼（有人新增欄位、或某一步不再讀某個欄位時，這張表要跟著看一次）
EXPECTED_UNAFFECTED = {
    "library-card": {
        "fields_pool[date_of_birth].allowed_traps",   # fixture 抽到的陷阱，目前主題本來就不允許（#260 之前抽的）：快照已經有的問題不算
        "fields_pool[phone].allowed_traps",           # 同上（phone 的 similar_numbers）
        "fields_pool[house_number].group",            # group 只有抽題用；兩個欄位都抽到了，換名字不拆組
        "fields_pool[street_name].group",
        "fields_pool[branch].type",                   # fixture 的骨架是 #321 之前抽的（branch 是 word），主題已改成 place，骨架本來就對不上：快照已經有的問題不算
        # 值域只有抽題用，抽到的值凍結在骨架（#406，文字候選 #409）
        "fields_pool[date_of_birth].values", "fields_pool[house_number].values", "fields_pool[phone].values", "fields_pool[student_number].values", "fields_pool[pickup_day].values",
        "fields_pool[reason].values", "fields_pool[interest].values", "fields_pool[notification].values",
    },
    "volunteer-programme": {"announce"},              # 兩個情境都有自己的 announce，主題層的那句輪不到
    "memory-sleep": {"about"},                        # Section 4 的 prompt 只讀 title；播報用情境自己的 announce
}


@pytest.mark.parametrize("tid, make", [
    ("library-card", lambda tmp: s1_set(tmp / "results")),
    ("volunteer-programme", lambda tmp: with_plan(drawn(tmp / "results", "s2-volunteer-0001", "volunteer-programme", variant="open-day"))),
    ("study-spaces-project", lambda tmp: with_plan(drawn(tmp / "results", "s3-study-0001", "study-spaces-project"))),
    ("memory-sleep", lambda tmp: with_plan(drawn(tmp / "results", "s4-memory-0001", "memory-sleep", variant="undergraduate"))),
])
def test_every_field_of_the_topic_either_affects_the_set_or_is_known_not_to(tmp_path, tid, make):
    d = make(tmp_path)
    unaffected = []
    for path, name in leaves(topic(tid), d):
        if name == "id":
            continue                                                     # 改 id 等於刪掉舊的：來源已刪，另有測試
        topics = copy.deepcopy(TOPICS)
        mutate(topic(tid, topics), path)
        r = compare_set(d, topics)
        assert r["state"] != "same", name
        if r["state"] == "unaffected":
            unaffected.append(name)
    assert sorted(unaffected) == sorted(EXPECTED_UNAFFECTED.get(tid, set())), unaffected


def test_field_changes_align_arrays_by_id():
    old = {"variants": [{"id": "a", "setting": "x"}, {"id": "b", "setting": "y"}], "about": "z"}
    new = {"variants": [{"id": "b", "setting": "y"}, {"id": "a", "setting": "x2"}, {"id": "c"}], "host": "A"}
    assert field_changes(old, new) == [("variants[a].setting", "changed"), ("variants[c]", "added"), ("variants", "reordered"),
                                       ("about", "removed"), ("host", "added")]


# ---------------------------------------------------------------- T4 重產指令

def cmds(r):
    return [c.split("uv run python -m src ", 1)[1] for c in r["commands"]]


def test_commands_for_each_earliest_step(tmp_path, monkeypatch):
    root = tmp_path / "results"
    monkeypatch.setenv("QG_RESULTS", str(root))                     # 位置就是 results_dir()：不加 QG_RESULTS 前綴
    d = s1_set(root)
    p = shlex.quote(str(d))
    note = shlex.quote("主題 library-card 改過，同步快照（topic-usage）")

    def run(topics):
        [s] = usage("library-card", [root], topics)["roots"][0]["sets"]
        assert all(not c.startswith("QG_RESULTS") for c in s["commands"])
        return cmds(s)

    assert run(TOPICS) == []
    assert run(edited("library-card", lambda t: variant_of(t, "student").update(setting="New."))) == [
        f"snapshot {p} --refresh-topic", f"accept {p} skeleton --note {note}", f"run {p} --from plan --force --text claude"]
    assert run(edited("library-card", lambda t: t.update(country="US"))) == [
        f"snapshot {p} --refresh-topic", f"cast {p} --recast", f"accept {p} skeleton --note {note}", f"run {p} --from plan --force --text claude"]
    seed = json.loads((d / "skeleton.json").read_text())["seed"]
    assert run(edited("library-card", lambda t: t["fields_pool"].remove(pool(t, "branch")))) == [
        f"run --new --section 1 --topic library-card --variant student --seed {seed} --text claude"]
    deleted = run(edited("library-card", lambda t: t["variants"].remove(variant_of(t, "student"))))
    assert deleted == [f"run --new --section 1 --topic library-card --variant {shlex.quote('<從 resident、parent 選一個>')} --seed {seed} --text claude"]
    assert run(without("library-card")) == []                       # 來源已刪：不印


def test_commands_for_speak_and_other_location(s2_set):
    r = usage("volunteer-programme", [s2_set.parent.parent],
              edited("volunteer-programme", lambda t: variant_of(t, "welcome-evening").update(announce="You will hear X.")))
    [s] = r["roots"][0]["sets"]
    prefix = f"QG_RESULTS={shlex.quote(str(s2_set.parent.parent))} uv run python -m src "
    p = shlex.quote(str(s2_set))
    assert s["commands"][0] == prefix + f"snapshot {p} --refresh-topic"
    assert s["commands"][-1] == prefix + f"run {p} --from speak --force"           # 只重錄：不花 AI 額度，不帶 --text


def test_exam_recompose_keeps_a_given_id_and_reminds(tmp_path):
    _, b, s1, s2 = two_roots(tmp_path)
    topics = edited("volunteer-programme", lambda t: variant_of(t, "welcome-evening").update(setting="New."))
    e = next(e for e in usage("volunteer-programme", [b / "results"], topics)["roots"][0]["exams"] if e["exam_id"] == "exam-x")
    assert e["needs_recompose"] is True
    assert e["commands"][-1].endswith(f"exam {shlex.quote(str(s1))} {shlex.quote(str(s2))} --id exam-x")
    assert any("待審" in n for n in e["notes"]) and any("--title" in n for n in e["notes"])


def test_exam_with_computed_id_does_not_add_id(tmp_path):
    _, b, s1, s2 = two_roots(tmp_path)
    eid = exam_id_of([s1.name, s2.name])
    shutil.move(b / "results" / "exams" / "exam-x", b / "results" / "exams" / eid)
    shutil.move(b / "results" / "out" / "exams" / "exam-x", b / "results" / "out" / "exams" / eid)
    topics = edited("volunteer-programme", lambda t: variant_of(t, "welcome-evening").update(setting="New."))
    e = next(e for e in usage("volunteer-programme", [b / "results"], topics)["roots"][0]["exams"] if e["exam_id"] == eid)
    assert "--id" not in e["commands"][-1]


def test_exam_with_a_redrawn_section_gets_a_placeholder_and_keeps_its_id(tmp_path):
    """#355：改版一律同編號覆蓋，重抽一段也沿用原本的考卷編號"""
    _, b, s1, _ = two_roots(tmp_path)
    topics = edited("volunteer-programme", lambda t: t["variants"].remove(variant_of(t, "welcome-evening")))
    e = next(e for e in usage("volunteer-programme", [b / "results"], topics)["roots"][0]["exams"] if e["exam_id"] == "exam-x")
    assert e["commands"][-1].endswith(f"exam {shlex.quote(str(s1))} <新的 S2 題組> --id exam-x")
    assert any("沿用原本的考卷編號" in n for n in e["notes"]) and any("下架" in n for n in e["notes"])


def test_exam_with_computed_id_and_a_redrawn_section_still_keeps_its_id(tmp_path):
    _, b, s1, s2 = two_roots(tmp_path)
    eid = exam_id_of([s1.name, s2.name])
    shutil.move(b / "results" / "exams" / "exam-x", b / "results" / "exams" / eid)
    shutil.move(b / "results" / "out" / "exams" / "exam-x", b / "results" / "out" / "exams" / eid)
    topics = edited("volunteer-programme", lambda t: t["variants"].remove(variant_of(t, "welcome-evening")))
    e = next(e for e in usage("volunteer-programme", [b / "results"], topics)["roots"][0]["exams"] if e["exam_id"] == eid)
    assert e["commands"][-1].endswith(f"<新的 S2 題組> --id {eid}")


# snapshot --refresh-topic

def test_refresh_topic_replaces_only_the_topic_then_accept_makes_it_current(lib_set):
    def old(t):
        variant_of(t, "student")["setting"] = "Old setting."
    edit_snapshot(lib_set, old)
    before = json.loads((lib_set / "content.json").read_text())
    files = {p.name: p.read_bytes() for p in lib_set.iterdir() if p.is_file() and p.name not in ("content.json", "events.jsonl")}
    code, out, _ = qgen("snapshot", lib_set, "--refresh-topic")
    assert code == 0, out
    after = json.loads((lib_set / "content.json").read_text())
    assert after["topic"] == topic("library-card")
    assert after["recipes"] == before["recipes"] and after["profile"] == before["profile"]
    assert {p.name: p.read_bytes() for p in lib_set.iterdir() if p.is_file() and p.name not in ("content.json", "events.jsonl")} == files
    code, out, _ = qgen("status", lib_set)
    assert "輸入已改：topic" in out
    assert qgen("accept", lib_set, "skeleton", "--note", "同步")[0] == 0
    skeleton = {o["stage"]: o for o in check_chain(load_meta(lib_set), read_set(lib_set), {**load_content(), "topics": [after["topic"]],
                                                                                          "recipes": after["recipes"], "profile": after["profile"]})}["skeleton"]
    assert skeleton["state"] == "ok"
    code, out, _ = qgen("snapshot", lib_set, "--refresh-topic")
    assert code == 0 and "不用同步" in out


def test_refresh_topic_refuses_a_deleted_topic(lib_set):
    for name in ("skeleton.json", "content.json"):
        f = lib_set / name
        obj = json.loads(f.read_text())
        (obj if name == "skeleton.json" else obj["topic"])["topic" if name == "skeleton.json" else "id"] = "gone-topic"
        f.write_text(json.dumps(obj))
    before = (lib_set / "content.json").read_bytes()
    code, _, err = qgen("snapshot", lib_set, "--refresh-topic")
    assert code == 1 and "gone-topic" in err and (lib_set / "content.json").read_bytes() == before


def test_refresh_topic_refuses_a_set_without_snapshot(tmp_path):
    d = stamped_fixture(tmp_path)
    code, _, err = qgen("snapshot", d, "--refresh-topic")
    assert code == 2 and not (d / "content.json").exists()


def test_end_to_end_announce_changed_then_follow_the_printed_commands(s2_set):
    """主題的播報改了 → topic-usage 說只要重錄 → 照印出的指令同步快照、accept → 再查一次就一致；run --from speak 會重錄。"""
    root = s2_set.parent.parent
    edit_snapshot(s2_set, lambda t: variant_of(t, "welcome-evening").update(announce="You will hear an old sentence."))
    code, out, _ = qgen("topic-usage", "volunteer-programme", root, "--json")
    assert code == 0
    [s] = json.loads(out)["roots"][0]["sets"]
    assert (s["state"], s["redo_from"]) == ("inconsistent", "speak")
    for c in s["commands"][:-1]:                                    # 最後一行是錄音（要語音模型），這裡只看 dry-run
        env, rest = c.split(" uv run python -m src ", 1)
        assert env == f"QG_RESULTS={shlex.quote(str(root))}"
        assert qgen(*shlex.split(rest), results=root)[0] == 0
    code, out, _ = qgen("topic-usage", "volunteer-programme", root, "--json")
    assert json.loads(out)["roots"][0]["sets"][0]["state"] == "same"
    last = shlex.split(s["commands"][-1].split(" uv run python -m src ", 1)[1])
    code, _, err = qgen(*last, "--dry-run", results=root)
    assert code == 0 and "speak" in err and "--force" in err


# ---------------------------------------------------------------- T5 指令、兩種輸出、只讀

def fingerprint(root):
    return {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in sorted(Path(root).rglob("*")) if p.is_file()}


def test_cli_text_and_json_and_read_only(tmp_path):
    a, b, s1, s2 = two_roots(tmp_path)
    edit_snapshot(s2, lambda t: variant_of(t, "welcome-evening").update(setting="Old setting."))
    before = fingerprint(tmp_path)
    code, out, err = qgen("topic-usage", "volunteer-programme", a, b)
    assert code == 0, err
    assert out.startswith("主題 volunteer-programme（Section 2「")
    assert f"比對的主題檔：{ROOT / 'content' / 'topics' / 'volunteer-programme.json'}" in out
    assert "s2-volunteer-0001  情境 welcome-evening" in out and "不一致，從 plan 重出" in out
    assert "相關欄位：variants[welcome-evening].setting（改了）" in out
    assert "exam-x  2 段  已合成" in out and "S2 s2-volunteer-0001 不一致（S1 是別的主題，不在這次比對）" in out
    assert f"重產指令（在 {ROOT} 執行）" in out and "--refresh-topic" in out
    code, out, _ = qgen("topic-usage", "volunteer-programme", a, "--json", b)       # --json 夾在位置中間也行
    u = json.loads(out)
    assert code == 0 and u["topic"] == "volunteer-programme" and u["topic_exists"] is True
    assert [r["path"] for r in u["roots"]] == [str(a), str(b / "results")]
    assert u["roots"][1]["sets"][0]["state"] == "inconsistent"
    assert fingerprint(tmp_path) == before                                         # AC-4：跑前跑後每個檔案的內容和修改時間都一樣


def test_cli_overview_lists_every_topic_and_deleted_ones(tmp_path):
    a, b, s1, s2 = two_roots(tmp_path)
    gone = drawn(a, "s4-gone-0001", "memory-sleep", variant="undergraduate")
    for name, key in (("skeleton.json", None), ("content.json", "topic")):
        f = gone / name
        obj = json.loads(f.read_text())
        (obj[key] if key else obj)["topic" if not key else "id"] = "gone-topic"
        f.write_text(json.dumps(obj))
    before = fingerprint(tmp_path)
    code, out, _ = qgen("topic-usage", a, b, "--json")
    o = json.loads(out)
    rows = {r["topic"]: r for r in o["topics"]}
    assert code == 0 and len([r for r in o["topics"] if r["exists"]]) == len(TOPICS)
    assert rows["library-card"]["sets"] == 1 and rows["library-card"]["exams"] == 1
    assert rows["volunteer-programme"]["sets"] == 1 and rows["volunteer-programme"]["exams"] == 2
    assert rows["gone-topic"] == {"topic": "gone-topic", "section": 4, "exists": False, "sets": 1, "inconsistent": 1, "no_snapshot": 0, "exams": 0}
    code, out, _ = qgen("topic-usage", a, b)
    assert code == 0 and "主題檔已經沒有（來源已刪）" in out and "gone-topic  題組 1 套" in out
    code, out, _ = qgen("topic-usage", "gone-topic", a)
    assert code == 0 and "主題檔已經沒有這個 id：來源已刪" in out and "s4-gone-0001" in out and "來源已刪" in out
    assert "重產指令（在" not in out and "不印重產指令" in out
    assert fingerprint(tmp_path) == before


def test_cli_bad_location_exits_2(tmp_path):
    code, _, err = qgen("topic-usage", "library-card", tmp_path)
    assert code == 2 and "不是 results 資料夾" in err
    assert qgen("topic-usage", "library-card", "--nope")[0] == 2
    assert qgen("topic-usage", "library-card", "no-such-folder")[0] == 2           # 兩個都不是路徑：只能有一個主題 id


def test_cli_given_a_set_folder_by_mistake_writes_nothing(lib_set):
    """位置給成題組資料夾（有 meta.json）：結束碼 2，也不能在題組裡留下 events.jsonl（AC-4）。"""
    before = fingerprint(lib_set)
    assert qgen("topic-usage", "library-card", lib_set)[0] == 2
    assert fingerprint(lib_set) == before


def test_cli_topic_id_can_come_after_the_locations(tmp_path):
    a, _, s1, _ = two_roots(tmp_path)
    code, out, _ = qgen("topic-usage", a, "--json", "library-card")
    assert code == 0 and json.loads(out)["topic"] == "library-card" and json.loads(out)["roots"][0]["path"] == str(a)


def test_cli_default_location_is_results_dir(tmp_path):
    a, _, s1, _ = two_roots(tmp_path)
    code, out, _ = qgen("topic-usage", "library-card", "--json", results=a)
    assert code == 0 and json.loads(out)["roots"][0]["path"] == str(a)


def test_overview_counts_inconsistent(tmp_path):
    a, b, s1, s2 = two_roots(tmp_path)
    o = overview([a, b / "results"], edited("library-card", lambda t: variant_of(t, "student").update(setting="x")))
    row = next(r for r in o["topics"] if r["topic"] == "library-card")
    assert row["inconsistent"] == 1


def _exam_for_title(title):
    s = {"section": 1, "set_id": "s1-a", "set_path": "/x/s1-a", "state": "stale"}
    return {"exam_id": "11111111", "root": "/x", "title": title, "section_titles": ["Tour"], "sections": [s]}


@pytest.mark.parametrize("title,warned", [("Test 004", False), ("Tour (11111111)", False), ("Mock 1", True)])
def test_test_nnn_title_is_a_default_title_and_not_warned(title, warned):
    e = _exam_for_title(title)
    _, notes = exam_commands(e, e["sections"], lambda p: {"commands": [], "redo_from": "plan"})
    assert any("另外給的" in n for n in notes) == warned
