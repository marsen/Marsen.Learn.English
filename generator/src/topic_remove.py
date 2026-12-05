"""topic-remove（#323）：刪一個主題，主題檔和分配表（content/allocation.json）一起清。

- 主題檔 content/topics/<id>.json 刪掉。
- 分配表裡用到它的格子改成 null（待補）；apart 裡有它的那幾對刪掉。
- 已產出的題組、考卷不受影響（要下架由管理員在網站手動刪）。
分配表的改法是純函式 remove_from_allocation，檔案讀寫在 _run。
"""
import copy
import json

from .errors import StepError
from .paths import content_dir
from .steps.base import Step

SECTION_KEYS = ("s1", "s2", "s3", "s4")


def slot_topic(slot):
    """格子裡的主題 id：S1 是字串，S2–S4 是 [主題, 情境]，待補是 None。"""
    return slot[0] if isinstance(slot, list) else slot


def remove_from_allocation(allocation, topic_id):
    """回傳 (新的分配表, 報告)；不改傳進來的物件。
    報告：{"slots": [(套號, 'sN'), …], "apart": [[a, b], …]}。"""
    new = copy.deepcopy(allocation)
    slots = []
    for s in new["sets"]:
        for k in SECTION_KEYS:
            if slot_topic(s.get(k)) == topic_id:
                s[k] = None
                slots.append((s["set"], k))
    removed = [p for p in new["apart"] if topic_id in p]
    new["apart"] = [p for p in new["apart"] if topic_id not in p]
    return new, {"slots": slots, "apart": removed}


def dump_allocation(allocation):
    """照現有檔案的版面寫：每套、每對 apart 各佔一行。"""
    def one(x):
        return json.dumps(x, ensure_ascii=False)
    sets = ",\n".join("  " + one(s) for s in allocation["sets"])
    apart = ",\n".join("  " + one(p) for p in allocation["apart"])
    return f'{{\n "note": {one(allocation["note"])},\n "sets": [\n{sets}\n ],\n "apart": [\n{apart}\n ]\n}}\n'


def format_report(topic_id, report, dry_run):
    verb = "會" if dry_run else "已"
    lines = [f"{'（--dry-run，不改任何檔）' if dry_run else ''}主題 {topic_id}",
             f"  {verb}刪除主題檔：content/topics/{topic_id}.json"]
    if report["slots"]:
        lines.append(f"  分配表 {len(report['slots'])} 個格子{verb}變成待補（null）：")
        lines += [f"    第 {n} 套 {k.upper()}" for n, k in report["slots"]]
    else:
        lines.append("  分配表沒有用到這個主題")
    if report["apart"]:
        lines.append(f"  apart {verb}刪除 {len(report['apart'])} 對：")
        lines += [f"    {a} / {b}" for a, b in report["apart"]]
    lines += ["", "提醒：已產出的題組、考卷不受影響；要下架請管理員在網站手動刪。",
              "待補的格子要補上新主題，才能量產那一套（挑主題時跳過 null 格子）。"]
    return "\n".join(lines)


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    unknown = [k for k in flags if k != "dry-run"]
    if unknown or len(args) != 1:
        raise StepError("用法：topic-remove <主題 id> [--dry-run]", 2)
    topic_id = args[0]
    f = content_dir() / "topics" / f"{topic_id}.json"
    if not f.is_file():
        raise StepError(f"找不到主題：{topic_id}（content/topics/{topic_id}.json 不存在），沒有改任何東西", 2)
    path = content_dir() / "allocation.json"
    new, report = remove_from_allocation(json.loads(path.read_text(encoding="utf-8")), topic_id)
    dry = "dry-run" in flags
    if not dry:
        path.write_text(dump_allocation(new), encoding="utf-8")
        f.unlink()
    return {"stdout": format_report(topic_id, report, dry)}


topic_remove = Step(name="topic-remove", kind="command", needs=[], produces=[], run=_run)
