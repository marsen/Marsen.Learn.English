"""#327 整個角色換聲音（工作室「角色聲音」，也能在終端機用）：只換一個角色，只重錄它的片段，舊聲音的錄音留著、換回來不重念。

  revoice <題組> --role A                       列出 A 能換的聲音（同口音、性別、年齡；拼字的角色只列能拼字的），不改檔
  revoice <題組> --role A --to <聲音> [--dry-run]   只換 A：其他角色原封不動抄進 voice.json，接著只重錄 A 的片段
  audition <題組> <角色> <聲音>                  用那個聲音念一句試聽（這個角色自己的一句，拼字的角色再加一段拼字），存 audio/auditions/<聲音>.npy

- voice.json 格式不變（每個角色一份完整的聲音資料），錄音優先讀它；skeleton.json 不動。
- 換聲音：先替這個角色的舊版本補記 voice（no_kokoro.tag_old_takes），寫 voice.json，再照片段紀錄重新組合（no_kokoro.record）：
  其他角色、旁白用原本選定的版本不重念；這個角色的片段，這個聲音念過的直接選回那一版（make_audio 的 Takes.reusable），沒念過的才念。
- 還沒錄音的新題組只寫 voice.json；有整段錄音、沒有片段紀錄的舊題組擋下。
設計見 docs/327-…/designs/design-role-revoice.md。"""
import json
from pathlib import Path

from .core.cast import describe, engine_of, role_candidates
from .core.events import log_event
from .core.jsonio import write_json
from .errors import StepError
from .no_kokoro import _book, _talk, effective_cast, exam_commands, exams_by_set, record, recorded, tag_old_takes
from .providers.speech import get_speech_provider
from .steps.base import Step

USAGE = "用法：revoice <題組> --role <A|B> [--to <聲音>] [--dry-run]"
AUDITION_USAGE = "用法：audition <題組> <A|B> <聲音>"
ROLES = ("A", "B")
AUDITION_WORDS = (8, 30)        # 試聽句：這個角色第一句 8～30 個字的對話（太短聽不出、太長要等）


def set_dir(arg):
    """題組資料夾（給路徑）或 results/sets 裡的編號。"""
    p = Path(arg)
    if p.is_dir():
        return p.resolve()
    from .studio import find
    return find(arg)


def take_voice(sl, t):
    """這一版是哪個聲音念的：新錄的版本有記；沒記的舊版本，key 和片段一樣就是片段現在的聲音，否則不知道（None）。"""
    return t.get("voice") or (sl.get("voice") if t.get("key") == sl.get("key") else None)


def to_record(book, role, voice_id):
    """換成這個聲音要錄幾片：這個角色的片段裡，沒有這個聲音念過的版本的片數。"""
    return sum(1 for s in _talk(book) if s.get("speaker") == role and not any(take_voice(s, t) == voice_id for t in s["takes"]))


def auditions_dir(d):
    return Path(d) / "audio" / "auditions"


def candidates(d, cast, role, voices, book):
    """工作室、終端機列出的候選：[{id, engine, accent, gender, age, can_spell, spell_checked, current, todo, audition}]。"""
    out = []
    for v in role_candidates(cast, role, voices):
        out.append({k: v.get(k) for k in ("id", "engine", "accent", "gender", "age", "can_spell", "spell_checked")} | {
            "current": v["id"] == cast[role]["id"],
            "todo": to_record(book, role, v["id"]) if book else None,
            "audition": (auditions_dir(d) / f"{v['id']}.npy").exists(),
        })
    return out


def roles_view(d, voices):
    """studio 的 roles：每個角色現在的聲音和能換的聲音；沒有片段紀錄（不能只重錄一個角色）是 None。"""
    book, cast = _book(d), effective_cast(d)
    if book is None or not cast:
        return None
    return [{"role": r, "speller": cast.get("speller") == r,
             "voice": {k: cast[r].get(k) for k in ("id", "accent", "gender", "age")} | {"engine": engine_of(cast[r])},
             "candidates": candidates(d, cast, r, voices, book)}
            for r in ROLES if cast.get(r)]


def _role(cast, flags_role):
    role = flags_role if isinstance(flags_role, str) else None
    if role not in ROLES or not cast.get(role):
        have = "、".join(r for r in ROLES if cast.get(r))
        raise StepError(f"這套題的角色只有 {have}；{USAGE}", 2)
    return role


def _line(c):
    spell = "能拼字" + ("" if c["spell_checked"] else "（還沒人聽過）") if c["can_spell"] else "不拼字"
    if c["current"]:
        state = "目前的聲音"
    elif c["todo"] == 0:
        state = "這套錄過，換回來不用重錄"
    elif c["todo"] is None:
        state = "還沒錄音"
    else:
        state = f"換上要錄 {c['todo']} 片"
    return f"  {c['id']}（{c['engine']}，{spell}）：{state}"


def run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    unknown = [k for k in flags if k not in ("role", "to", "dry-run")]
    if unknown or not args:
        raise StepError(f"{'不認得的參數：' + '、'.join('--' + k for k in unknown) + chr(10) if unknown else ''}{USAGE}", 2)
    d = set_dir(args[0])
    cast = effective_cast(d)
    if not cast:
        raise StepError("這套題沒有選角；先跑 cast", 2)
    role = _role(cast, flags.get("role"))
    book = _book(d)
    voices = ctx["content"]["voices"]
    cands = candidates(d, cast, role, voices, book)
    head = f"{d.name} {role}：{cast[role]['id']}（{describe(cast[role])}{'，拼字' if cast.get('speller') == role else ''}）"
    to = flags.get("to")
    if not isinstance(to, str):
        return {"stdout": "\n".join([head, "能換的聲音：", *map(_line, cands)])}
    pick = next((c for c in cands if c["id"] == to), None)
    if pick is None:
        raise StepError(f"{to} 不能當 {role}：要同口音、同性別、同年齡{'、能拼字' if cast.get('speller') == role else ''}，"
                        f"也不能和另一個角色同一個聲音。能換的：{'、'.join(c['id'] for c in cands) or '沒有'}", 2)
    if pick["current"]:
        return {"stdout": f"{head}\n已經是 {to}，沒有要換的"}
    fresh = book is None and not recorded(d)
    if book is None and not fresh:
        raise StepError(f"{d.name} 沒有片段紀錄（audio/takes.json），不能只重錄一個角色；要換就 revoice 後整套重錄", 1)
    new = {**cast, role: next(v for v in voices["voices"] if v["id"] == to)}
    plan = f"{head} → {to}（{pick['engine']}）：" + ("還沒錄音，只換聲音，之後照常 run 錄音" if fresh else f"重錄 {pick['todo']} 片")
    follow = exam_commands([{"set": d.name, "do": "swap"}], exams_by_set())
    if "dry-run" in flags:
        return {"stdout": "\n".join([plan, "--dry-run：只列出，沒有改任何檔", *(["換完要重組的完整考卷：", *follow] if follow else [])])}
    print(plan, flush=True)
    event = {"role": role, "voice": to, "was": cast[role]["id"]}
    if fresh:
        write_json(d / "voice.json", new)
        log_event(d, "revoice", 0, 0, **event)
        return {"stdout": "只寫了 voice.json；之後照常錄音（錄音讀 voice.json）"}
    tag_old_takes(d, {role})
    write_json(d / "voice.json", new)
    record(d, ctx["content"], event)
    out = [f"{d.name} 的 {role} 換成 {to}。接著：", f"  uv run python -m src listen results/sets/{d.name} --text claude"]
    if follow:
        out += ["換過的題組用在這些完整考卷，要重組：", *follow]
    return {"stdout": "\n".join(out)}


def audition_parts(book, role, speller):
    """試聽念什麼：這個角色第一句 8～30 個字的對話（沒有就挑最長的一句）；這個角色在這套拼字的話，再接它的第一段拼字。
    片段紀錄的拼字文字是「K, I, M.」，還原成字母清單。"""
    talk = [s for s in _talk(book) if s.get("speaker") == role]
    says = [s for s in talk if s.get("kind") == "say"]
    if not says:
        raise StepError(f"{role} 在這套沒有說話的片段，沒有句子可以試聽", 1)
    lo, hi = AUDITION_WORDS
    say = next((s for s in says if lo <= len(s["text"].split()) <= hi), None) or max(says, key=lambda s: len(s["text"].split()))
    parts = [["say", say["text"]]]
    spell = next((s for s in talk if s.get("kind") == "spell"), None) if speller else None
    if spell:
        parts.append(["spell", [x.strip() for x in spell["text"].rstrip(".").split(",") if x.strip()]])
    return parts


def _audition(ctx):
    args = ctx["args"]
    if len(args) < 3:
        raise StepError(AUDITION_USAGE, 2)
    d = set_dir(args[0])
    cast, book = effective_cast(d), _book(d)
    if not cast:
        raise StepError("這套題沒有選角；先跑 cast", 2)
    role = _role(cast, args[1])
    if book is None:
        raise StepError(f"{d.name} 沒有片段紀錄（audio/takes.json），沒有句子可以試聽", 1)
    voice = next((v for v in role_candidates(cast, role, ctx["content"]["voices"]) if v["id"] == args[2]), None)
    if voice is None:
        raise StepError(f"{args[2]} 不能當 {role}（revoice {args[0]} --role {role} 列出能換的聲音）", 2)
    req = {"voice": voice, "parts": audition_parts(book, role, cast.get("speller") == role)}
    try:
        get_speech_provider("mixed")["synthesize"](set_dir=d, out_dir=auditions_dir(d), extra=("--audition", json.dumps(req, ensure_ascii=False)))
    except RuntimeError as e:
        raise StepError(f"試聽沒錄好：{e}", 1)
    return {"stdout": f"試聽：{auditions_dir(d) / (voice['id'] + '.npy')}"}


audition = Step(name="audition", kind="command", needs=[], produces=[], run=_audition)

