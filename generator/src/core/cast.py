"""選角：依種子替店員 A、客人 B 選聲音。同一個種子永遠選到一樣的角色，不影響抽題用的亂數。"""
from .prng import create_rng

NAME_TYPES = {"name_spelled", "place"}
CAST_SEED = 0x5EED
ACCENT_WORDS = {"en-US": "American English", "en-GB": "British English"}
PEOPLE = {("young", "f"): "young woman", ("young", "m"): "young man", ("middle", "f"): "middle-aged woman",
          ("middle", "m"): "middle-aged man", ("old", "f"): "older woman", ("old", "m"): "older man"}


def _distinct(a, b):
    """同性別時，年齡或口音至少一項不同，兩人才聽得出差別。"""
    return a["id"] != b["id"] and (a["gender"] != b["gender"] or a["age"] != b["age"] or a["accent"] != b["accent"])


SOLO_AGES = ("middle", "old")


def assign_cast(skeleton, voices, speakers=("A", "B"), host="A", accent=None):
    """accent：Host 的口音要跟這份題目的國家一樣（#284）；None 表示不限（主題沒寫國家，國家反過來由 Host 決定）。
    只在 Host 的候選名單多一個條件，亂數抽取的次數和順序不變。"""
    rng = create_rng(skeleton["seed"] ^ CAST_SEED)

    def fits(role, pool):
        if role != host or not accent:
            return pool
        picked = [v for v in pool if v["accent"] == accent]
        if not picked:
            raise ValueError(f"Host {role} 要 {accent} 口音，聲音名單裡沒有符合其他條件的聲音")
        return picked

    if len(speakers) == 1:
        # 一人獨白（例如 Section 4 的學術演講）：只選一個聲音，中年或老年，不是播報員，不拼字
        pool = [v for v in voices["voices"] if v["id"] != voices["announcer"] and v["age"] in SOLO_AGES]
        return {speakers[0]: rng.pick(fits(speakers[0], pool)), "speller": None}
    spells = any(s["type"] in NAME_TYPES or s["trap"] == "spelling" for s in skeleton["slots"])
    pool = [v for v in voices["voices"] if v["id"] != voices["announcer"]]
    ages = voices["customer_ages"].get(skeleton["variant"])
    gender_a, gender_b = rng.pick([("m", "m"), ("m", "f"), ("f", "m"), ("f", "f")])
    customers = [v for v in pool if v["gender"] == gender_b and (not ages or v["age"] in ages) and (not spells or v["can_spell"])]
    b = rng.pick(fits("B", customers))
    a = rng.pick(fits("A", [v for v in pool if v["gender"] == gender_a and _distinct(v, b)]))
    return {"A": a, "B": b, "speller": "B" if spells else None}


REVOICE_SEED = 0x70CE


def revoice(skeleton, voices):
    """換聲音但不動角色：A、B 沿用原本的口音、性別、年齡和拼字角色，只從目前的聲音名單裡重抽聲音，
    寫好的對話因此不用改。同一個種子永遠抽到一樣的聲音。"""
    cast = skeleton["cast"]
    rng = create_rng(skeleton["seed"] ^ REVOICE_SEED)
    pool = [v for v in voices["voices"] if v["id"] != voices["announcer"]]
    out = {"speller": cast["speller"]}
    for role in [r for r in ("A", "B") if r in cast]:      # 一人獨白（Section 2、4）只有 A
        old = cast[role]
        same = [v for v in pool if (v["accent"], v["gender"], v["age"]) == (old["accent"], old["gender"], old["age"])
                and (cast["speller"] != role or v["can_spell"]) and v["id"] != (out.get("A") or {}).get("id")]
        if not same:
            raise ValueError(f"{role}（{describe(old)}{'，要拼字' if cast['speller'] == role else ''}）在目前的聲音名單裡沒有可選的聲音")
        out[role] = rng.pick(same)
    return out


def describe(person):
    return f"{PEOPLE[(person['age'], person['gender'])]}, {ACCENT_WORDS[person['accent']]}"


def cast_note(cast):
    """給 AI 的選角說明。"""
    lines = ["  Names, titles and family roles must fit each speaker's gender and age, and each speaker's wording must fit their accent."]
    if cast["speller"]:
        lines.append(f"  Only speaker {cast['speller']} may spell anything letter by letter. The other speaker never spells a word out.")
    return "\n".join(lines)


CATEGORIES = [(a, g, age) for a in ("en-GB", "en-US") for g in ("f", "m") for age in ("young", "middle", "old")]


def voice_coverage(voices):
    """每一類（口音 × 性別 × 年齡）有幾個聲音能念對話、幾個能拼字、其中幾個拼字還沒經人聽過。播報的聲音不算。"""
    pool = [v for v in voices["voices"] if v["id"] != voices["announcer"]]
    out = []
    for a, g, age in CATEGORIES:
        vs = [v for v in pool if (v["accent"], v["gender"], v["age"]) == (a, g, age)]
        spell = [v for v in vs if v["can_spell"]]
        out.append({"accent": a, "gender": g, "age": age, "talk": len(vs), "spell": len(spell),
                    "unchecked": sum(1 for v in spell if not v.get("spell_checked"))})
    return out
