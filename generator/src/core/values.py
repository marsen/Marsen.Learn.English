"""替 Section 1 的答案抽值：電話、日期、星期、數字、金額（#406）和文字答案（#409）由程式抽，AI 照用。

值域寫在主題檔 `fields_pool[].values`，沒寫的欄位不抽，仍由 AI 填。寫法只有這幾種：
  {"range": [lo, hi], "step": 1, "similar_range": [lo, hi]}   數字；similar_range 只在 similar_numbers 陷阱用（配方不再出，#407）
  {"digits": [lo, hi]}                                        幾碼的編號，不以 0 開頭
  {"days": [lo, hi], "months": [1, …], "same_month_as": "<field_id>"}   日期，寫成「23 May」
  {"weekdays": ["Monday", …]}                                 星期
  {"words": ["train", …]}                                     文字答案的候選
  {"phone": true}                                             虛構號段的電話，前綴在考試設定
值域可以另帶 "variants": {"<情境>": {…}}，那個情境整組換用裡面那份，不和預設合併。
也可以帶 "with": {"<field_id>": {…}}（寫在情境裡面也行）：同一套也抽到那個欄位時，整組換用裡面那份；符合好幾個就用寫在最前面的。
抽到的值寫進骨架 slots[].value／wrong_value，從此凍結；用自己的亂數，不影響抽題和選角。
避開重複只有一條規則：挑候選值裡用過次數最少的，同次數才用亂數。"""
import re
from collections import Counter
from pathlib import Path

from .answer import appears_in, confusable_twins
from .jsonio import read_json
from .normalize import normalize
from .prng import create_rng

VALUES_SEED = 0xDA7A
WRONG_VALUE_TRAPS = ("self_correction", "distractor")
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_CODE_SAMPLES = 200          # 編號太多列不完，抽這麼多個當候選


def _code(lo, hi, rng):
    length = lo + rng.int(hi - lo + 1)
    return "".join([str(1 + rng.int(9)), *[str(rng.int(10)) for _ in range(length - 1)]])


def spaced_prefix(profile):
    """虛構電話號段：07700900 → 07700 900。"""
    return re.sub(r"^(\d{5})(\d{3})$", r"\1 \2", profile["fiction"]["phone_prefix"])


def _printed(topic, field_id):
    """這個欄位那一列，學生在題目卷上看得到的字（和驗證 V6 看的一樣）。"""
    form = topic["form"]
    row = next(r for r in form["rows"] if field_id == r.get("field_id") or f"{{{field_id}}}" in r.get("template", ""))
    return " | ".join([form["title"], form["instruction"], row["label"], re.sub(r"\{\w*\}", " | ", row.get("template", ""))])


def candidates(field, trap, topic, profile, rng):
    """這個欄位配這個陷阱時可以用的值：題目卷那一列已經印出來的不用；similar_numbers 只留含 13／30 這種數字的。"""
    spec = field["values"]
    if "range" in spec:
        lo, hi = spec.get("similar_range", spec["range"]) if trap == "similar_numbers" else spec["range"]
        out = [str(n) for n in range(lo, hi + 1, spec.get("step", 1))]
    elif "digits" in spec:
        out = [_code(*spec["digits"], rng) for _ in range(_CODE_SAMPLES)]
    elif "days" in spec:
        lo, hi = spec["days"]
        out = [f"{d} {MONTH_NAMES[m - 1]}" for m in spec["months"] for d in range(lo, hi + 1)]
    elif "weekdays" in spec:
        out = list(spec["weekdays"])
    elif "words" in spec:
        out = list(spec["words"])
    elif spec.get("phone"):
        out = [f"{spaced_prefix(profile)} {n:03d}" for n in range(1000)]
    else:
        raise ValueError(f"看不懂欄位 {field['field_id']} 的值域：{spec}")
    printed = _printed(topic, field["field_id"])
    return [x for x in out if not appears_in(x, printed) and (trap != "similar_numbers" or confusable_twins(x))]


def for_variant(field, variant):
    """這個情境用的欄位：值域有寫這個情境就整組換掉，沒寫就用預設。"""
    override = field["values"].get("variants", {}).get(variant)
    return {**field, "values": override} if override else field


def for_set(field, drawn):
    """同一套也抽到 with 寫的欄位時，值域整組換用那一份；符合好幾個就用寫在最前面的。"""
    spec = next((v for k, v in field["values"].get("with", {}).items() if k in drawn), None)
    return {**field, "values": spec} if spec else field


def _key(value):
    return re.sub(r"\s", "", normalize(value))


_WEEKDAY_KEYS = {_key(d) for d in WEEKDAYS}


def used_values(sets_dir, skip=None):
    """同一個 sets 資料夾裡 Section 1 題組用過的答案，skip 是正在重抽的自己。回傳 {範圍: Counter}，範圍見 _scope。
    程式抽的看骨架，更早的題組看 plan.json；星期只算程式抽的：舊題組七成是星期四，算進去新題組會一直避開它。
    AI 自己想的文字答案，同欄位每個不同的答案只算 1 次（#409）：照次數算，以前最常出現的答案會變成一定不會出現。"""
    used, written, skip = {}, set(), Path(skip).resolve() if skip else None
    for f in sorted(Path(sets_dir).glob("*/skeleton.json")):
        if skip and f.parent.resolve() == skip:
            continue
        try:
            counted, once = _answers_in(f.parent)
        except (ValueError, KeyError, TypeError, AttributeError):      # 寫到一半或手改壞的題組，不該讓新題抽不出來
            continue
        for scope, key in counted:
            used.setdefault(scope, Counter())[key] += 1
        written.update(once)
    for scope, key in written:                                         # 全部讀完再加，結果和檔案順序無關
        used.setdefault(scope, Counter())[key] += 1
    return used


def _answers_in(set_dir):
    """一套題組用過的答案：(照次數算的, 只算 1 次的)，都是 [(範圍, 值)]。檔案缺東西就直接丟錯，由 used_values 整套略過。"""
    skeleton = read_json(set_dir / "skeleton.json")
    if skeleton.get("ielts_section", 1) != 1:
        return [], []
    plan = set_dir / "plan.json"
    answers = {a["question_id"]: a["answer"] for a in read_json(plan)["answers"]} if plan.exists() else {}
    counted, once = [], []
    for s in skeleton["slots"]:
        value = s.get("value") or answers.get(s["question_id"])
        if not value:
            continue
        item = (_scope(skeleton["topic"], s, value), _key(value))
        if s.get("value") or s["type"] != "word":
            counted.append(item)
        elif item[0] != "weekday":
            once.append(item)
    return counted, once


def _scope(topic_id, slot, value):
    """在哪個範圍裡避開重複：電話、星期看全部 Section 1，其他看同主題的同一個欄位。"""
    if slot["type"] == "phone":
        return "phone"
    return "weekday" if _key(value) in _WEEKDAY_KEYS else (topic_id, slot["field_id"])


def _pick(pool, used, rng):
    fewest = min(used[_key(x)] for x in pool)
    return rng.pick([x for x in pool if used[_key(x)] == fewest])


def _month(value):
    return value.split()[-1]


def fill_values(skeleton, topic, profile, out=None):
    """回傳骨架的 slots，有值域的欄位加上 value（self_correction、distractor 另有 wrong_value）。
    out 是題組資料夾：給了就避開同一層其他題組用過的值；沒給就只看種子。同一套裡的值全部不同。"""
    rng = create_rng(skeleton["seed"] ^ VALUES_SEED)
    drawn = {s["field_id"] for s in skeleton["slots"]}
    fields = {f["field_id"]: for_set(for_variant(f, skeleton["variant"]), drawn) for f in topic["fields_pool"] if f.get("values")} if "fields_pool" in topic else {}
    slots = [s for s in skeleton["slots"] if s["field_id"] in fields]
    pools = {s["field_id"]: candidates(fields[s["field_id"]], s["trap"], topic, profile, rng) for s in slots}
    used = used_values(Path(out).resolve().parent, skip=out) if out and slots else {}
    chosen, taken = {}, set()

    def choose(slot, month):
        pool = [x for x in pools[slot["field_id"]] if _key(x) not in taken and (month is None or _month(x) == month)]
        if not pool:
            raise ValueError(f"欄位 {slot['field_id']}（{slot['trap']}）的值域不夠抽")
        value = _pick(pool, used.get(_scope(skeleton["topic"], slot, pool[0]), Counter()), rng)
        taken.add(_key(value))
        return value

    def partner(slot):
        """要同月的那個日期欄位（這套有抽到才算）。"""
        ref = fields[slot["field_id"]]["values"].get("same_month_as")
        return ref if ref in pools else None

    # 可用的值少的先抽，免得被別題用光；要跟別的日期同月的排最後
    for s in sorted(slots, key=lambda s: (partner(s) is not None, len(pools[s["field_id"]]))):
        ref = partner(s)
        value = choose(s, _month(chosen[ref]["value"]) if ref else None)
        chosen[s["field_id"]] = {"value": value}
        if s["trap"] in WRONG_VALUE_TRAPS:                   # 日期改口時只改日，不改月份
            chosen[s["field_id"]]["wrong_value"] = choose(s, _month(value) if s["type"] == "date" else None)
    return [{**s, **chosen.get(s["field_id"], {})} for s in skeleton["slots"]]


def changed_values(slot, given):
    """骨架抽好的值沒照用的地方：[(鍵, 該有的值)]。plan 收回覆和驗證 V13 共用。
    骨架沒有 value（姓名、地名、舊題組）就不查；wrong_value 沒填另有規則在查。"""
    out = []
    if slot.get("value") and str(given.get("answer")).strip() != slot["value"]:
        out.append(("answer", slot["value"]))
    if slot.get("wrong_value") and given.get("wrong_value") and str(given["wrong_value"]).strip() != slot["wrong_value"]:
        out.append(("wrong_value", slot["wrong_value"]))
    return out
