"""步驟：draw（程式）— 抽籤
讀：主題庫（content/topics）、陷阱配方、考試設定、種子　寫：skeleton.json、paper.json、preview.html、meta.json
不用 AI。同樣的輸入與種子產生同樣的骨架；Section 1 的電話、日期、星期、數字、文字另外看同一層既有的題組，避開用過的值（core/values.py）。抽題的核心邏輯在本檔上半，檔案最下面是步驟本身。
"""
import time
from datetime import datetime, timezone
from pathlib import Path

from ..content import OTHER_SECTIONS, SNAPSHOT, for_section, section_of, snapshot_of
from ..core.amounts import draw_amounts
from ..core.artifact import make_artifact_info
from ..core.cast import NAME_TYPES
from ..core.jsonio import dumps
from ..core.locale import cast_for_topic
from ..core.notes import ai_notes, asked_notes
from ..core.preview import render_preview
from ..core.prng import create_rng
from ..core.say_check import SAY_RULES
from ..core.template import field_order
from ..core.values import fill_values
from ..errors import StepError
from .base import Step
from .paper import build_paper


class DrawError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _units_of(fields):
    by_group = {}
    units = []
    for f in fields:
        g = f.get("group")
        if not g:
            units.append([f])
            continue
        if g not in by_group:
            u = []
            by_group[g] = u
            units.append(u)
        by_group[g].append(f)
    return units


def _assign_traps(fields, counts, rng):
    """把配方的陷阱配到欄位上。每個欄位恰好一個陷阱，每個陷阱的數量符合配方。"""
    remaining = dict(counts)
    order = sorted(fields, key=lambda f: (len(f["allowed_traps"]), f["field_id"]))
    result = {}

    def go(i):
        if i == len(order):
            return all(n == 0 for n in remaining.values())
        f = order[i]
        for trap in rng.shuffle(f["allowed_traps"]):
            if not remaining.get(trap):
                continue
            remaining[trap] -= 1
            result[f["field_id"]] = trap
            if go(i + 1):
                return True
            remaining[trap] += 1
            del result[f["field_id"]]
        return False

    return result if go(0) else None


def draw_choice(seed, topic, recipes, profile, variant_id=None, previous_recipe=None):
    """單選、配對的題組（Section 2、3）：主題沒有欄位池，骨架只排題號、題型和陷阱配額，題目由 plan 那一步出。"""
    rng = create_rng(seed)
    variant = next((v for v in topic["variants"] if v["id"] == variant_id), None) if variant_id else rng.pick(topic["variants"])
    if not variant:
        raise DrawError("UNKNOWN_VARIANT", f"沒有這個情境變體：{variant_id}")
    kinds = [t["type"] for t in profile["question_types"]["value"] for _ in range(t["count"])]
    total = profile["question_count"]["value"]
    usable = [r for r in recipes if r["id"] != previous_recipe and sum(r["traps"].values()) == total == len(kinds)]
    if not usable:
        raise DrawError("NO_ELIGIBLE_CANDIDATE", f"排不出骨架：題型加起來 {len(kinds)} 題，沒有陷阱數量加起來是 {total} 的配方")
    recipe = rng.pick(usable)
    traps = rng.shuffle([t for t in sorted(recipe["traps"]) for _ in range(recipe["traps"][t])])
    seen = {}
    slots = []
    for i, kind in enumerate(kinds):
        seen[kind] = seen.get(kind, 0) + 1
        slots.append({"question_id": f"q{i + 1:02d}", "field_id": f"{kind}_{seen[kind]}", "type": kind, "trap": traps[i], "answer_policy": "letter", "max_words": 1})
    return {"seed": seed, "topic": topic["id"], "variant": variant["id"], "recipe": recipe["id"], "slots": slots,
            "artifact": make_artifact_info(topic, recipes, profile)}


def draw_notes(seed, topic, recipes, profile, variant_id=None, previous_recipe=None):
    """筆記表由 AI 寫的題組（考試設定有 notes_source，#405）：不用欄位池，骨架只排題號和陷阱，句子和答案由 plan 那一步寫。
    notes.asked 是這個情境問過的句子（這裡只有主題檔寫的；寫進題組資料夾時 _run 再併入同層的題組）。"""
    rng = create_rng(seed)
    variant = next((v for v in topic["variants"] if v["id"] == variant_id), None) if variant_id else rng.pick(topic["variants"])
    if not variant:
        raise DrawError("UNKNOWN_VARIANT", f"沒有這個情境變體：{variant_id}")
    total = profile["question_count"]["value"]
    usable = [r for r in recipes if r["id"] != previous_recipe and sum(r["traps"].values()) == total]
    if not usable:
        raise DrawError("NO_ELIGIBLE_CANDIDATE", f"排不出骨架：沒有陷阱數量加起來是 {total} 的配方")
    recipe = rng.pick(usable)
    traps = rng.shuffle([t for t in sorted(recipe["traps"]) for _ in range(recipe["traps"][t])])
    slots = [{"question_id": f"q{i:02d}", "field_id": f"note_{i}", "type": "word", "trap": trap, "answer_policy": "exact_word", "max_words": 1}
             for i, trap in enumerate(traps, 1)]
    return {"seed": seed, "topic": topic["id"], "variant": variant["id"], "recipe": recipe["id"], "slots": slots,
            "notes": {"title": topic["form"]["title"], "instruction": topic["form"]["instruction"], "asked": asked_notes(topic, variant["id"])},
            "artifact": make_artifact_info(topic, recipes, profile)}


def draw_from_topic(seed, topic, recipes, profile, variant_id=None, previous_recipe=None):
    if "question_types" in profile:                           # 單選、配對的 section；Section 1、4 的設定沒有這一項，走原本的路
        return draw_choice(seed, topic, recipes, profile, variant_id, previous_recipe)
    if (profile.get("notes_source") or {}).get("value") == "ai":      # 沒有這一項（Section 1、舊的 Section 4 快照）就照主題檔的欄位池抽
        return draw_notes(seed, topic, recipes, profile, variant_id, previous_recipe)
    rng = create_rng(seed)
    total = profile["question_count"]["value"]
    max_attempts = profile["max_draw_attempts"]["value"]
    if variant_id:
        variant = next((v for v in topic["variants"] if v["id"] == variant_id), None)
    else:
        variant = rng.pick(topic["variants"])
    if not variant:
        raise DrawError("UNKNOWN_VARIANT", f"沒有這個情境變體：{variant_id}")

    pool = [f for f in topic["fields_pool"] if not f.get("only_variants") or variant["id"] in f["only_variants"]]
    units = _units_of(pool)
    row_index = field_order(topic)
    candidates = rng.shuffle([r for r in recipes if r["id"] != previous_recipe])
    reasons = []
    max_names = (profile.get("max_name_questions") or {}).get("value", total)
    if "second_name_chance" in profile and rng.next() < profile["second_name_chance"]["value"]:   # 沒設定時不多抽亂數，舊種子結果不變
        max_names += 1

    for recipe in candidates:
        s = sum(recipe["traps"].values())
        if s != total:
            reasons.append(f"{recipe['id']}: 陷阱數量加起來是 {s}，不是 {total}")
            continue
        for _ in range(max_attempts):
            chosen = []
            for unit in rng.shuffle(units):
                if len(chosen) + len(unit) <= total:
                    chosen.extend(unit)
                if len(chosen) == total:
                    break
            if len(chosen) != total:
                continue
            if sum(1 for f in chosen if f["type"] in NAME_TYPES) > max_names:
                continue
            traps = _assign_traps(chosen, recipe["traps"], rng)
            if not traps:
                continue
            ordered = sorted(chosen, key=lambda f: row_index[f["field_id"]])
            slots = []
            for i, f in enumerate(ordered):
                slot = {"question_id": f"q{i + 1:02d}", "field_id": f["field_id"], "type": f["type"], "trap": traps[f["field_id"]],
                        "answer_policy": f["answer_policy"], "max_words": f["max_words"]}
                if f.get("group"):
                    slot["group"] = f["group"]
                if f.get("max_value"):
                    slot["max_value"] = f["max_value"]
                slots.append(slot)
            return {"seed": seed, "topic": topic["id"], "variant": variant["id"], "recipe": recipe["id"], "slots": slots,
                    "artifact": make_artifact_info(topic, recipes, profile)}
        reasons.append(f"{recipe['id']}: 試了 {max_attempts} 次，欄位池配不出這個配方")
    raise DrawError("NO_ELIGIBLE_CANDIDATE", f"排不出骨架。{'；'.join(reasons)}")


def draw(seed, topics, recipes, profile, history=None, now=None, previous_recipe=None, variant_id=None):
    """從主題池抽一個主題（排除冷卻中的），再排骨架。"""
    rng = create_rng(seed)
    now = now or datetime.now(timezone.utc)
    cooldown = profile["topic_cooldown_days"]["value"] * 86400
    cooling = {h["topic"] for h in (history or []) if (now - _parse_time(h["drawn_at"])).total_seconds() < cooldown}
    open_ = [t for t in topics if t["id"] not in cooling]
    if not open_:
        raise DrawError("NO_ELIGIBLE_TOPIC", "所有主題都在冷卻期內")
    topic = rng.pick(open_)
    skeleton = draw_from_topic(rng.int(2 ** 31), topic, recipes, profile, variant_id, previous_recipe)
    return {**skeleton, "seed": seed}


def _parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def pick_section(content, topic_id=None, section=None):
    """先決定 section：--section 指定的，或由 --topic 的主題推出來，都沒有就是 1。
    回傳 (section, 可抽的主題, 配方, 設定)；主題不存在、section 對不上或沒有那個 section 的設定就丟 ValueError。"""
    everything = [t for n in (1, *OTHER_SECTIONS) for t in (for_section(content, n) or {}).get("topics", [])]
    named = next((t for t in everything if t["id"] == topic_id), None) if topic_id else None
    if topic_id and not named:
        raise ValueError(f"沒有這個主題：{topic_id}")
    if section is None:
        section = section_of(named) if named else 1
    try:
        section = int(section)
    except (TypeError, ValueError):
        raise ValueError(f"--section 要是 1 到 4 的數字：{section}") from None
    if named and section_of(named) != section:
        raise ValueError(f"主題 {topic_id} 是 Section {section_of(named)}，不是 Section {section}")
    rules = for_section(content, section)
    topics = [named] if named else (rules or {}).get("topics")
    if not rules or not topics:
        raise ValueError(f"還沒有 Section {section} 的主題或設定")
    return section, topics, rules["recipes"], rules["profile"]


def _run(ctx):
    flags, content = ctx["flags"], ctx["content"]
    seed = int(float(flags["seed"])) if "seed" in flags else int(time.time() * 1000) % 2 ** 31
    try:
        section, topics, recipes, profile = pick_section(content, flags.get("topic"), flags.get("section"))
    except ValueError as e:
        raise StepError(str(e), 2)
    try:
        skeleton = draw(seed, topics, recipes, profile, variant_id=flags.get("variant"), previous_recipe=flags.get("previous-recipe"))
    except DrawError as e:
        raise StepError(f"{e.code}: {e}", 2)
    topic = next(t for t in topics if t["id"] == skeleton["topic"])
    if section != 1:
        skeleton["ielts_section"] = section                  # Section 1 不寫，骨架和以前一個字都不差
    try:
        skeleton["cast"], skeleton["locale"] = cast_for_topic(skeleton, topic, content["voices"])
        skeleton["slots"] = fill_values(skeleton, topic, profile, flags.get("out"))
    except ValueError as e:
        raise StepError(str(e), 2)
    if ai_notes(skeleton):                                  # 同一個資料夾裡的題組問過什麼（同情境）、用過什麼數字（同主題，#414），抽題當下凍結進骨架
        out = Path(flags["out"]).resolve() if flags.get("out") else None
        if out:
            skeleton["notes"]["asked"] = asked_notes(topic, skeleton["variant"], out.parent, skip=out)
        skeleton["amounts"] = draw_amounts(seed, topic["id"], skeleton["variant"], out and out.parent, skip=out)
    skeleton["say_rules"] = SAY_RULES
    result = {"stdout": dumps(skeleton)}
    if flags.get("out"):
        paper = build_paper(topic=topic, skeleton=skeleton)
        Path(flags["out"]).mkdir(parents=True, exist_ok=True)
        result.update({
            "dir": Path(flags["out"]).resolve(),
            "files": {"skeleton.json": skeleton, "paper.json": paper, "preview.html": render_preview(paper, skeleton),
                      SNAPSHOT: snapshot_of(topic, recipes, profile)},
            "create_meta": {"skeleton": skeleton, "stages": ["skeleton", "paper"]},
            "stderr": [f"已寫入 {flags['out']}/skeleton.json、paper.json、preview.html、content.json、meta.json"],
        })
    return result


STEP = Step(name="draw", kind="program", needs=[], produces=["skeleton.json", "paper.json", "preview.html", "content.json", "meta.json"], chain="skeleton", run=_run)
