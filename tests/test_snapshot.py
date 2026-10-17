"""題組自帶內容快照：改題庫不會讓進行中的題組過期。"""
import copy
import json

from qgen.content import content_for, load_content
from qgen.core.meta import check_chain, load_meta, read_set

from .test_run import qgen, stamped_fixture


def skeleton_state(d, content):
    return {o["stage"]: o for o in check_chain(load_meta(d), read_set(d), content)}["skeleton"]


def test_draw_copies_topic_recipes_and_profile_into_the_set(tmp_path):
    d = tmp_path / "s1-snap-0001"
    code, _, _ = qgen("draw", "--seed", 42, "--topic", "library-card", "--out", d)
    assert code == 0
    snap = json.loads((d / "content.json").read_text(encoding="utf-8"))
    lib = load_content()
    assert snap["topic"] == next(t for t in lib["topics"] if t["id"] == "library-card")
    assert snap["recipes"] == lib["recipes"] and snap["profile"] == lib["profile"]


def test_editing_the_library_does_not_stale_a_set_with_a_snapshot(tmp_path):
    d = stamped_fixture(tmp_path)
    assert qgen("snapshot", d)[0] == 0
    lib = load_content()
    edited = copy.deepcopy(lib)
    for t in edited["topics"]:
        t["title"] = t.get("title", "") + "（改過）"
    edited["profile"]["target_words"] = {"min": 1, "max": 2}
    assert skeleton_state(d, edited)["state"] != "ok"                      # 沒套用快照：看到題庫變了
    assert skeleton_state(d, content_for(d, edited))["state"] == "ok"       # 套用快照：不受影響


def test_set_without_snapshot_still_follows_the_library(tmp_path):
    d = stamped_fixture(tmp_path)
    edited = copy.deepcopy(load_content())
    edited["profile"]["target_words"] = {"min": 1, "max": 2}
    assert content_for(d, edited) is edited
    assert skeleton_state(d, edited)["state"] == "stale"


def test_snapshot_command_adopts_only_when_library_matches_what_was_used(tmp_path):
    d = stamped_fixture(tmp_path)
    meta = json.loads((d / "meta.json").read_text())
    meta["inputs"]["topic"] = "0000000000000000"                              # 抽題當時的主題檔和現在不同
    (d / "meta.json").write_text(json.dumps(meta))
    code, _, err = qgen("snapshot", d)
    assert code == 1 and "topic" in err and not (d / "content.json").exists()


def test_snapshot_is_idempotent(tmp_path):
    d = stamped_fixture(tmp_path)
    assert qgen("snapshot", d)[0] == 0
    code, out, _ = qgen("snapshot", d)
    assert code == 0 and "已經有" in out
