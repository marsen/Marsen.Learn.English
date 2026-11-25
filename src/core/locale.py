"""這份題目的國家和 Host（#284）。

- 國家：情境的 country → 主題的 country → 都沒有就用 Host 聲音的口音反推。
- Host：主題的 host（說話者 id），沒寫當 A。S1 是店員、S2／S4 是講者、S3 是導師（或先開口的學生）。
- Host 的口音跟著國家選；其他角色哪一國都可以。
"""

COUNTRIES = {
    "GB": {"accent": "en-GB", "name": "the United Kingdom", "spelling": "British", "people": "British"},
    "US": {"accent": "en-US", "name": "the United States", "spelling": "American", "people": "American"},
}
COUNTRY_OF_ACCENT = {c["accent"]: k for k, c in COUNTRIES.items()}


def host_of(topic):
    return (topic or {}).get("host", "A")


def declared_country(topic, variant_id=None):
    """主題或情境寫明的國家；都沒寫回傳 None（之後由 Host 的口音決定）。寫了對照表沒有的國家就丟 ValueError。"""
    variant = next((v for v in (topic or {}).get("variants", []) if v.get("id") == variant_id), None) or {}
    country = variant.get("country") or (topic or {}).get("country")
    if country and country not in COUNTRIES:
        raise ValueError(f"主題 {topic.get('id')} 的國家 {country} 沒有對應的口音（目前只有 {'、'.join(COUNTRIES)}）")
    return country


def accent_of(country):
    return COUNTRIES[country]["accent"] if country else None


def make_locale(topic, variant_id, cast):
    """抽籤選角後寫進骨架的 locale：{"country", "host"}。主題沒寫國家時，用 Host 聲音的口音反推。"""
    host = host_of(topic)
    country = declared_country(topic, variant_id) or COUNTRY_OF_ACCENT.get(((cast or {}).get(host) or {}).get("accent"))
    return {"country": country, "host": host}


def cast_for_topic(skeleton, topic, voices):
    """選角（Host 的口音跟著國家）並算出 locale。回傳 (cast, locale)；國家沒有對應口音、或抽不到聲音就丟 ValueError。"""
    from .cast import assign_cast
    host = host_of(topic)
    speakers = [s["id"] for s in topic["speakers"]]
    if host not in speakers:
        raise ValueError(f"主題 {topic.get('id')} 的 host {host} 不是說話者之一（{'、'.join(speakers)}）")
    cast = assign_cast(skeleton, voices, speakers=speakers, host=host, accent=accent_of(declared_country(topic, skeleton.get("variant"))))
    return cast, make_locale(topic, skeleton.get("variant"), cast)


def locale_of(obj):
    """題組（skeleton 或 plan）的 locale。舊題組沒有 locale：有選角就照 A 的口音反推（規則「以 Host 為準」），否則 None。"""
    if not obj:
        return None
    if obj.get("locale"):
        return obj["locale"]
    a = ((obj.get("cast") or {}).get("A") or {}).get("accent")
    return {"country": COUNTRY_OF_ACCENT[a], "host": "A", "derived": True} if a in COUNTRY_OF_ACCENT else None


def locale_note(locale, cast, section=1):
    """給寫稿、出題的 AI 的說明：國家、Host、拼法、用詞。"""
    if not locale or not locale.get("country"):
        return ""
    c = COUNTRIES[locale["country"]]
    other = next(v for k, v in COUNTRIES.items() if k != locale["country"])
    speakers = [k for k in (cast or {}) if k != "speller"]
    lines = [f"  Country: this set takes place in {c['name']}. Speaker {locale['host']} is the host of the recording and is {c['people']}."]
    if len(speakers) > 1 and section == 3:
        lines.append(f"  Speaker {locale['host']} speaks first.")
    sample = "colour, centre, neighbour, organise, travelled, programme" if locale["country"] == "GB" else "color, center, neighbor, organize, traveled, program"
    lines.append(f"  Spelling: the question paper and the WHOLE transcript use {c['spelling']} spelling ({sample}), "
                 f"whoever is speaking: even the lines of a speaker with another accent are spelled the {c['spelling']} way. "
                 f"Never mix in {other['spelling']} spellings.")
    if len(speakers) > 1:
        lines.append("  Word choice: each speaker uses the everyday words of their own country, which matches their accent "
                     "(a British speaker says \"flat\", \"petrol\", \"mobile\"; an American says \"apartment\", \"gas\", \"cell phone\"). "
                     "When the two speakers' words for the same thing differ, one of them adopts the other's word, or a speaker switches "
                     "in mid-sentence (\"the flat, sorry, the apartment\"); they do not keep using different words for the same thing.")
    else:
        lines.append("  Word choice: the speaker uses the everyday words of their own country, which matches their accent.")
    return "\n".join(lines)
