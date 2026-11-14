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


def assign_cast(skeleton, voices):
    rng = create_rng(skeleton["seed"] ^ CAST_SEED)
    spells = any(s["type"] in NAME_TYPES or s["trap"] == "spelling" for s in skeleton["slots"])
    pool = [v for v in voices["voices"] if v["id"] != voices["announcer"]]
    ages = voices["customer_ages"].get(skeleton["variant"])
    gender_a, gender_b = rng.pick([("m", "m"), ("m", "f"), ("f", "m"), ("f", "f")])
    customers = [v for v in pool if v["gender"] == gender_b and (not ages or v["age"] in ages) and (not spells or v["can_spell"])]
    b = rng.pick(customers)
    a = rng.pick([v for v in pool if v["gender"] == gender_a and _distinct(v, b)])
    return {"A": a, "B": b, "speller": "B" if spells else None}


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
