"""#405：Section 4 的筆記表由 AI 每套自己寫。認得出新題組、問過的句子、規則、從抽題到驗證的整條鏈，以及舊題組不受影響。"""
import copy
import json

import pytest

from src import orchestrator
from src.cli import main
from src.content import content_for, load_content
from src.core.meta import check_chain, load_meta, prompt_hash, read_set, stamp
from src.core.notes import ai_notes, asked_notes, is_repeat, notes_problems, paper_from_plan, same_word, with_notes
from src.core.prompt_kit import prompt_key, section_of, step_prompt_file
from src.errors import AssembleError
from src.orchestrator import run_stages
from src.runner import run_step
from src.steps import step_by_name
from src.steps.bundle import answers_with_notes
from src.steps.draw import DrawError, draw, pick_section
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt, plan_problems
from src.steps.validate import validate
from src.topic_usage import all_topics, compare_set
from tests.test_run import without_ai_notes

C = load_content()
OLD = without_ai_notes(C)
IDS = [f"q{i:02d}" for i in range(1, 11)]
TITLES = ["How Babies Learn Language", "Write ONE WORD ONLY for each answer."]
# (段標題, 句子, 答案)：不和 infant-language 主題檔的句子重複
NOTES = [
    ("A day at the nursery", "Staff kept a written diary of every ____ sung in the morning.", "rhyme"),
    ("A day at the nursery", "Toddlers chose the label they had first heard from a ____.", "cousin"),
    ("A day at the nursery", "Snack time produced longer turns than the time spent in the ____.", "garden"),
    ("Recording at home", "Researchers sewed a tiny recorder inside each child's ____.", "jacket"),
    ("Recording at home", "The first machines failed whenever somebody switched on a ____.", "kettle"),
    ("Recording at home", "Families could delete a file by pressing a green ____.", "button"),
    ("School years", "Teachers noticed fewer spelling mistakes in the weekly ____.", "letter"),
    ("School years", "Pupils who moved house lost confidence for about one ____.", "term"),
    ("School years", "The most useful support came from an older ____.", "sibling"),
    ("School years", "One city paid for books printed on thick ____.", "card"),
]


def notes(rows=NOTES):
    return [{"question_id": q, "section": s, "note": n, "answer": a} for q, (s, n, a) in zip(IDS, rows)]


def changed(i, **kw):
    out = notes()
    out[i] = {**out[i], **kw}
    return out


def problems(ns, asked=(), country="GB"):
    return notes_problems(ns, IDS, TITLES, country, asked)


def reply(skeleton, rows=None):
    """一份合規則的 plan 回覆。"""
    trap = {s["question_id"]: s["trap"] for s in skeleton["slots"]}
    return {"scenario": {"setting": "A lecture hall.", "accent": "en-GB"},
            "values": [{**n, "accepted": [], **({"wrong_value": f"decoy{'abcdefghij'[i]}"} if trap[n["question_id"]] == "distractor" else {})}
                       for i, n in enumerate(rows or notes())]}


def script_reply(plan):
    """一份過得了驗證的講稿：每題一段，答案句彼此隔 35 個字以上。"""
    fill = "They then spent a while explaining how the work had been organised and why nobody had tried it that way in earlier projects of this kind anywhere else in the region at all."
    turns = [{"id": "t1", "speaker": "A", "text": "Good morning, everyone. Today we carry on with our course on early speech. The archive now holds 48,500 recordings."}]
    evidence = []
    for i, a in enumerate(plan["answers"], 2):
        quote = f"What they wrote down was {a['answer']}."
        wrong = f" It was not {a['wrong_value']}, though." if a.get("wrong_value") else ""
        turns.append({"id": f"t{i}", "speaker": "A", "text": f"{fill} {quote}{wrong} {fill}"})
        evidence.append({"question_id": a["question_id"], "turn": f"t{i}", "quote": quote, **({"note": "n"} if a["trap"] != "none" else {})})
    return {"turns": turns, "evidence": evidence}


def new_set(tmp_path, name="s4-infant-0001", seed=3):
    d = tmp_path / "sets" / name
    assert main(["draw", "--seed", str(seed), "--topic", "infant-language", "--variant", "bilingual-children", "--out", str(d)]) == 0
    return d


def load(d, name):
    return json.loads((d / name).read_text(encoding="utf-8"))


def put(f, obj):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return f


def state(d):
    return {o["stage"]: o["state"] for o in check_chain(load_meta(d), read_set(d), content_for(d, C))}


# ---- 比對用的小工具 ----

@pytest.mark.parametrize("a, b, same", [
    ("delay", "delays", True), ("Bees", "bee", True), ("story", "stories", True), ("box", "boxes", True), ("leaf", "leaves", True),
    ("child", "children", True), ("neighbours", "neighbor", True), ("house", "houses", True), ("glass", "glasses", True),
    ("sentence", "phrase", False), ("gas", "glass", False), ("bus", "bush", False), ("villages", "villagers", False)])
def test_same_word_ignores_plural_and_spelling(a, b, same):
    assert same_word(a, b) is same and same_word(b, a) is same


def test_repeat_needs_enough_shared_content_words():
    old = "It was once thought that two languages caused ____ in young children."
    assert is_repeat("People once thought two languages caused ____ in children.", old)
    assert not is_repeat("Young children visited the museum with a ____.", old)              # 兩個實詞相同，但比例不到
    assert not is_repeat("Dogs like ____.", "Dogs hate ____ in winter.")                     # 只有一個相同


# ---- 規則 ----

def test_good_notes_have_no_problems():
    assert problems(notes()) == []


@pytest.mark.parametrize("ns, expected", [
    (notes()[:9], "exactly one entry"),
    (list(reversed(notes())), "in that order"),
    (changed(0, note="Staff kept a written diary of every song sung."), "exactly one blank"),
    (changed(0, note="Staff kept ____ and a diary of every ____ sung."), "exactly one blank"),
    (changed(0, note="Staff kept a written diary of every _____ sung."), "exactly one blank"),
    (changed(0, note="____ were written down by staff every morning."), "first word"),
    (changed(0, note="Staff kept a {written} diary of every ____ sung."), "curly brackets"),
    (changed(0, note="Staff sang one ____."), "has 4 words"),
    (changed(0, note="Staff " + "very " * 15 + "often sang one ____."), "has 20 words"),
    (changed(0, section=""), "`section`"),
    (changed(0, section="School years"), "next to each other"),
    (changed(9, section="Afterwards"), "at least 2"),
    ([{**n, "section": "One"} for n in notes()], "3 or 4 sections"),
    (changed(0, answer="two rhymes"), "exactly one lower-case"),
    (changed(0, answer="Rhyme"), "exactly one lower-case"),
    (changed(0, answer="well-known"), "exactly one lower-case"),
    (changed(0, answer=None), "exactly one lower-case"),
    (changed(0, answer="cousins"), "same word as the answer"),
    (changed(0, answer="book"), "already printed in the note of q10"),
    (changed(0, answer="recordings"), 'the heading "Recording at home"'),
    (changed(0, answer="baby"), 'the printed text "How Babies Learn Language"'),
    (changed(0, answer="word"), "the printed text \"Write ONE WORD"),
    (changed(0, note="Staff kept a colorful diary of every ____ sung."), 'write "colourful"'),
])
def test_each_rule_is_reported(ns, expected):
    if expected.startswith("the heading"):
        ns = [{**n, "section": "Recordings at home" if n["section"] == "Recording at home" else n["section"]} for n in ns]
        expected = 'the heading "Recordings at home"'
    assert expected in " ".join(problems(ns))


def test_repeats_of_asked_notes_are_reported_only_when_asked_is_given():
    asked = [{"note": "Parents bought a new ____ last winter.", "answers": ["coat", "jackets"]},
             {"note": "One city paid for story books printed on ____.", "answers": []}]
    found = problems(notes(), asked)
    assert len(found) == 2
    assert found[0].startswith('q04: the answer "jacket" was already used') and found[1].startswith("q10: this note repeats")
    assert problems(notes()) == []


# ---- 抽題 ----

def test_draw_writes_ten_generic_slots_and_freezes_what_was_asked():
    _, topics, recipes, profile = pick_section(C, "infant-language")
    for seed in range(1, 21):
        sk = draw(seed, topics, recipes, profile, variant_id="bilingual-children")
        assert [(s["question_id"], s["field_id"]) for s in sk["slots"]] == [(q, f"note_{i}") for i, q in enumerate(IDS, 1)]
        assert all((s["type"], s["answer_policy"], s["max_words"]) == ("word", "exact_word", 1) for s in sk["slots"])
        recipe = next(r for r in recipes if r["id"] == sk["recipe"])
        assert {t: n for t, n in recipe["traps"].items() if n} == {t: sum(s["trap"] == t for s in sk["slots"]) for t in {s["trap"] for s in sk["slots"]}}
        assert sk == draw(seed, topics, recipes, profile, variant_id="bilingual-children")
    assert sk["notes"]["title"] == "How Babies Learn Language" and len(sk["notes"]["asked"]) == 12
    assert ai_notes(sk) and paper_from_plan(sk)
    with pytest.raises(DrawError, match="沒有這個情境"):
        draw(1, topics, recipes, profile, variant_id="nope")


def test_without_the_setting_section4_is_drawn_from_the_topic_as_before():
    _, topics, recipes, profile = pick_section(OLD, "infant-language")
    sk = draw(3, topics, recipes, profile, variant_id="bilingual-children")
    assert "notes" not in sk and not ai_notes(sk) and not paper_from_plan(sk)
    assert {s["field_id"] for s in sk["slots"]} <= {f["field_id"] for f in topics[0]["fields_pool"]}


@pytest.mark.parametrize("topic_id", ["library-card", "volunteer-programme", "study-spaces-project"])
def test_other_sections_never_get_ai_notes(topic_id):
    _, topics, recipes, profile = pick_section(C, topic_id)
    assert "notes" not in draw(3, topics, recipes, profile)


def test_asked_merges_the_topic_with_sibling_sets_of_the_same_situation(tmp_path):
    a = new_set(tmp_path, "s4-infant-0001")
    sk = load(a, "skeleton.json")
    put(a / "plan.json", assemble_plan(sk, reply(sk), a.name))
    old = tmp_path / "sets" / "s4-infant-0002"                              # 舊題組：句子在題目卷，沒有 plan.form
    put(old / "skeleton.json", {"topic": "infant-language", "variant": "bilingual-children", "slots": []})
    put(old / "paper.json", {"rows": [{"parts": [{"text": "Regular contact with"}, {"blank": "q01"}, {"text": "helps keep the home language alive."}]},
                                      {"parts": [{"text": "Parents should use the language in which they usually tell"}, {"blank": "q02"}, {"text": "."}]}]})
    put(old / "plan.json", {"answers": [{"question_id": "q01", "answer": "grandparents"}, {"question_id": "q02", "answer": "jokes"}]})
    put(tmp_path / "sets" / "s4-infant-0003" / "skeleton.json", {"topic": "infant-language", "variant": "first-words", "slots": []})
    before = {f: f.read_bytes() for f in old.iterdir()}

    asked = {x["note"]: x["answers"] for x in load(new_set(tmp_path, "s4-infant-0004"), "skeleton.json")["notes"]["asked"]}
    assert len(asked) == 12 + 10                                            # 主題檔 12 句，加新題組 10 句；舊題組的句子和主題檔同一句
    assert asked["Regular contact with ____ helps keep the home language alive."] == ["grandparents"]
    assert asked["Parents should use the language in which they usually tell ____."] == ["jokes"]
    assert asked[NOTES[3][1]] == ["jacket"]
    assert {f: f.read_bytes() for f in old.iterdir()} == before
    # 抽題之後才做好的同情境題組不會改到已經抽好的骨架
    assert len(load(a, "skeleton.json")["notes"]["asked"]) == 12


def test_asked_works_for_a_topic_without_its_own_notes():
    t = copy.deepcopy(next(t for t in C["sections"]["4"]["topics"] if t["id"] == "infant-language"))
    t.pop("fields_pool")
    t["form"].pop("rows")
    t["form"].pop("section_styles")
    assert asked_notes(t, "first-words") == []
    sk = draw(1, [t], C["sections"]["4"]["recipes"], C["sections"]["4"]["profile"])
    assert "(none)" in build_plan_prompt(t, sk, C["sections"]["4"]["profile"])


# ---- 指示檔 ----

def test_only_new_sets_read_the_notes_instructions():
    new, old = {"ielts_section": 4, "notes": {"title": "x"}}, {"ielts_section": 4}
    assert (prompt_key(new), prompt_key(old), prompt_key({}), section_of(new)) == ("4-notes", 4, 1, 4)
    assert step_prompt_file("plan", "4-notes").name == "prompt.s4-notes.md"
    # 其他步驟照 section 讀檔、照 prompt_key 算指紋：兩邊要是同一個檔（#304）。哪天要加它們的 s4-notes 專用檔，讀檔的地方也要改用 prompt_key
    for name in ("script", "blind", "ai_review", "review_filter", "answer_fix", "listen"):
        assert step_prompt_file(name, "4-notes") == step_prompt_file(name, 4)


def test_old_section4_instructions_are_untouched():
    """現有的 Section 4 題組都用這幾個檔：動一個位元組，全部會被標成過期。要改就是決定讓它們過期。"""
    assert {n: prompt_hash(n, 4) for n in ("plan", "script", "blind", "ai_review")} == HASHES


HASHES = {"plan": "55ecf757015bec96", "script": "b3e9875be8062fc2", "blind": "b2e164365699e6da", "ai_review": "392f107a33978375"}


def test_plan_prompt_lists_what_was_asked_and_the_traps():
    _, topics, recipes, profile = pick_section(C, "infant-language")
    sk = draw(3, topics, recipes, profile, variant_id="bilingual-children")
    sk["notes"]["asked"][0]["answers"] = ["meals", "play"]
    p = build_plan_prompt(topics[0], sk, profile)
    assert "{{" not in p and "do NOT ask about these facts again" in p and "children who grow up with two languages" in p
    assert "- In many families, each parent speaks a different language during ____.   (answer: meals / play)" in p
    assert p.count("| DISTRACTOR") == sum(s["trap"] == "distractor" for s in sk["slots"])


# ---- plan 回覆 ----

def _skeleton():
    _, topics, recipes, profile = pick_section(C, "infant-language")
    return {**draw(3, topics, recipes, profile, variant_id="bilingual-children"), "ielts_section": 4, "locale": {"country": "GB", "host": "A"}}, topics[0], profile


def test_plan_stores_the_notes_in_the_shape_of_a_topic_form():
    sk, topic, _ = _skeleton()
    plan = assemble_plan(sk, reply(sk), "s")
    assert plan["form"]["rows"][3] == {"label": "Recording at home", "field_id": "note_4", "section": "Recording at home",
                                       "template": "Researchers sewed a tiny recorder inside each child's {}."}
    assert plan["form"]["section_styles"] == {"A day at the nursery": "list", "Recording at home": "list", "School years": "list"}
    t = with_notes(topic, plan)
    assert t["form"]["rows"] == plan["form"]["rows"] and t["form"]["title"] == topic["form"]["title"]
    assert with_notes(topic, {"answers": []}) is topic
    assert "form" not in answers_with_notes(plan, {"evidence": []})          # 成品的 answers 不收多的欄位（schema）


def test_plan_with_a_repeated_answer_or_missing_notes_is_refused():
    sk, _, _ = _skeleton()
    sk["notes"]["asked"].append({"note": "Something else entirely about ____.", "answers": ["kettles"]})
    assert any(p.startswith('q05: the answer "kettle" was already used') for p in plan_problems(sk, reply(sk)))
    with pytest.raises(AssembleError, match="筆記表有問題.*kettle"):
        assemble_plan(sk, reply(sk), "s")
    bare = {"values": [{k: v for k, v in x.items() if k not in ("section", "note")} for x in reply(sk)["values"]]}
    assert any("exactly one blank" in p for p in plan_problems(sk, bare))


# ---- 整條鏈 ----

def test_new_set_goes_from_draw_to_validate(tmp_path, fake):
    d = new_set(tmp_path)
    empty = load(d, "paper.json")
    assert sum(1 for r in empty["rows"] for p in r["parts"] if p.get("blank")) == 10 and (d / "preview.html").exists()
    sk = load(d, "skeleton.json")
    bad = reply(sk, changed(9, note="Children need to hear each language from more than one ____.", answer="singer"))     # 主題檔問過的句子
    plan = assemble_plan(sk, reply(sk), d.name)
    fake.queue(put(tmp_path / "r" / "bad.json", bad), put(tmp_path / "r" / "good.json", reply(sk)), put(tmp_path / "r" / "script.json", script_reply(plan)))
    log = []
    assert run_stages(d, C, until="validate", flags={"text": "claude"}, out=log.append) == 0, "\n".join(log)

    calls = fake.calls()
    assert len(calls) == 3 and "this note repeats one that was already asked" in calls[1]["prompt"]      # 重複 → 帶著原因自動重寫一次
    assert any("自動重寫（第 1 次）" in x for x in log) and any("照 plan 重組題目卷" in x for x in log)
    assert load(d, "plan.json") == plan
    paper = load(d, "paper.json")
    assert [r["section"] for r in paper["rows"]] == [s for s, _, _ in NOTES] and all(r["inline"] for r in paper["rows"])
    assert "[Recording at home] Researchers sewed a tiny recorder inside each child's (question q04) ." in calls[2]["prompt"]
    assert "| q04 | Researchers sewed a tiny recorder inside each child's ____ . | jacket |" in calls[2]["prompt"]
    s = state(d)
    assert [s[k] for k in ("skeleton", "plan", "paper", "script", "validate")] == ["ok"] * 5

    meta = load_meta(d)
    assert meta["stages"]["plan"]["prompt"] == prompt_hash("plan", "4-notes") != prompt_hash("plan", 4)
    events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert {e["prompt_hash"] for e in events if e.get("kind") == "plan"} == {prompt_hash("plan", "4-notes")}


def test_paper_goes_stale_with_the_plan_and_is_rebuilt(tmp_path):
    d = new_set(tmp_path)
    sk = load(d, "skeleton.json")
    put(d / "responses" / "plan.json", reply(sk))
    assert run_stages(d, C, until="paper") == 0 and state(d)["paper"] == "ok"
    put(d / "responses" / "plan.json", reply(sk, changed(0, note="Staff kept a private list of every ____ sung at lunch.")))
    assert run_stages(d, C, until="plan") == 0 and state(d)["paper"] == "stale"
    assert run_stages(d, C, until="paper") == 0 and state(d)["paper"] == "ok"
    assert "private list" in json.dumps(load(d, "paper.json"))


def test_v27_blocks_broken_notes_but_not_repeats():
    sk, topic, profile = _skeleton()
    plan = assemble_plan(sk, reply(sk), "s")
    sk["notes"]["asked"].append({"note": NOTES[0][1], "answers": ["rhyme"]})      # 重複不是驗證的事
    recipes = C["sections"]["4"]["recipes"]

    def check(p):
        return validate(sk, p, {"set_id": "s", **script_reply(p)}, build_paper(topic, p), topic, recipes, profile)
    good = check(plan)
    assert good["ok"], good["issues"]
    plan["form"]["rows"][0]["template"] = "Staff sang one {}."
    assert [i["rule"] for i in check(plan)["issues"] if i["level"] == "block"] == ["V27"]


def test_v27_is_a_plan_problem_the_script_is_not_rewritten(tmp_path, monkeypatch):
    called, lines = [], []
    monkeypatch.setattr(orchestrator, "_rewrite_script", lambda *a, **k: called.append(a) or 0)
    code = orchestrator._auto_rewrite(tmp_path, {}, {"text": "claude"}, lines.append, "擋  V27  筆記表不合規則：q01: …\n未通過")
    assert code == 1 and called == [] and "V27" in "\n".join(lines) and "--from plan" in "\n".join(lines)


# ---- 舊題組、topic-usage ----

def test_set_drawn_before_this_change_stays_up_to_date(tmp_path):
    """沒有 notes 的 Section 4 題組：每一階段照舊的指示檔登記，現在看還是最新；題目卷只看骨架。"""
    d = tmp_path / "sets" / "s4-infant-0001"
    flags = {"seed": "3", "topic": "infant-language", "variant": "bilingual-children", "out": str(d)}
    assert run_step(step_by_name("draw"), {"args": [], "flags": flags, "content": OLD}) == 0
    sk = load(d, "skeleton.json")
    values = {"values": [{"question_id": s["question_id"], "answer": f"word{'abcdefghij'[i]}", "wrong_value": "decoy"} for i, s in enumerate(sk["slots"])]}
    plan = assemble_plan(sk, values, d.name)
    assert "form" not in plan
    put(d / "plan.json", plan)
    put(d / "script.json", {"set_id": d.name, "turns": [], "evidence": []})
    meta, set_ = load_meta(d), read_set(d)
    for stage in ("plan", "script"):
        stamp(meta, set_, stage)
    stamp(meta, set_, "validate", {"ok": True})
    assert meta["stages"]["plan"]["prompt"] == HASHES["plan"] and meta["stages"]["paper"]["from"] == {"skeleton": meta["stages"]["skeleton"]["hash"]}
    s = {o["stage"]: o["state"] for o in check_chain(meta, set_, content_for(d, C))}
    assert [s[k] for k in ("skeleton", "plan", "paper", "script", "validate")] == ["ok"] * 5


def test_changing_the_topics_own_notes_does_not_touch_new_sets(tmp_path):
    d = new_set(tmp_path)
    sk = load(d, "skeleton.json")
    put(d / "plan.json", assemble_plan(sk, reply(sk), d.name))
    topics = copy.deepcopy(all_topics(C))
    assert compare_set(d, topics)["state"] == "same"
    t = next(t for t in topics if t["id"] == "infant-language")
    t["form"].pop("rows")
    t.pop("fields_pool")
    assert compare_set(d, topics)["state"] == "unaffected"
    t["variants"][1]["setting"] = "換一堂課"
    assert compare_set(d, topics)["redo_from"] == "plan"
