"""notes-compare（#405）：同情境的題組逐題對照，只讀。"""
from src.cli import main
from src.notes_compare import compare_notes
from src.steps.plan import assemble_plan
from tests.test_notes import load, new_set, notes, put, reply


def test_compare_counts_same_answers_and_repeated_notes():
    old = [{"question_id": "q01", "section": "", "note": "Parents bought a new ____ last winter.", "answer": "jackets"},
           {"question_id": "q02", "section": "", "note": "One city paid for story books printed on ____.", "answer": "cloth"}]
    r = compare_notes(notes(), old)
    assert (r["same_answers"], r["repeats"]) == (1, 1)
    assert [o["question_id"] for o in r["rows"][3]["same_answer"]] == ["q01"]
    assert r["rows"][9]["repeat"] and r["rows"][9]["nearest"]["question_id"] == "q02"
    assert compare_notes(notes(), [])["same_answers"] == 0


def test_notes_compare_command_only_reads(tmp_path, capsys):
    a, b = new_set(tmp_path, "s4-infant-0001"), new_set(tmp_path, "s4-infant-0002")
    for d in (a, b):
        sk = load(d, "skeleton.json")
        put(d / "plan.json", assemble_plan({**sk, "notes": {**sk["notes"], "asked": []}}, reply(sk), d.name))
    files = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    capsys.readouterr()
    assert main(["notes-compare", str(b)]) == 0
    out = capsys.readouterr().out
    assert "s4-infant-0002 對 s4-infant-0001：答案相同 10 題、字面重疊 10 題" in out and "inside each child's ____.（jacket）" in out
    assert main(["notes-compare", str(b), "--with", str(tmp_path)]) == 0 and "沒有同情境的其他題組" in capsys.readouterr().out
    assert main(["notes-compare"]) == 2 and main(["notes-compare", str(tmp_path)]) == 2
    assert {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()} == files
