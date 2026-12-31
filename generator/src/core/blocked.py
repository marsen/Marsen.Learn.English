"""曾被 AI 審稿擋下的意見（#309 AC-4～7）：記在 meta.json 的 review_blocked，要人 accept ai_review 才關。
審稿 info 級和盲答寫出沒收的寫法、AI 拿不準能不能收的，也記在這裡等人（#421）。
這裡只有純函式：不讀寫檔案，不 import meta／report（它們會用到這裡）。

每筆：question_id、category、severity、message、suggestion、at、review（那次 ai_review.json 的雜湊）、
basis（當時的內容，見 basis_of）；放行後加 released: {at, note}，不刪。
"""

from .artifact import hash_of

KEY = "review_blocked"
_RANK = {"info": 0, "warn": 1, "block": 2}
_FIELDS = ("question_id", "category", "severity", "message", "suggestion")


def same(a, b):
    """是不是同一條意見：題號、類別、內容都一樣。"""
    return all(a.get(k) == b.get(k) for k in ("question_id", "category", "message"))


def basis_of(set_):
    """被擋當時的內容，用來看之後改過沒有：plan、script 的雜湊，和補過的答案（answer_fix 的 added）的雜湊。
    answer_fix 的 findings 只是記每條意見判在哪一邊，變了不算補過答案；沒補過就是 None。"""
    added = (set_.get("answer_fix") or {}).get("added")
    return {**{k: hash_of(set_[k]) if set_.get(k) else None for k in ("plan", "script")}, "answer_fix": hash_of(added) if added else None}


def open_items(meta):
    """還沒有人放行的意見。"""
    return [x for x in (meta or {}).get(KEY) or [] if not x.get("released")]


def record(meta, findings, review, basis, at):
    """記下這次審稿擋的意見。已經有還開著的同一條就不重複記；放行過的不算，再報就是新的一筆。沒有意見就不動 meta。"""
    for f in findings:
        if any(same(f, x) for x in open_items(meta)):
            continue
        meta.setdefault(KEY, []).append({**{k: f.get(k) for k in _FIELDS}, "at": at, "review": review, "basis": basis, **({"unjudged": True} if f.get("unjudged") else {})})


def drop_unjudged(meta):
    """上次沒判斷到的寫法（AI 呼叫失敗或中斷，#421）這次判斷過了：移除那幾筆。放行過的留著。"""
    kept = [x for x in meta.get(KEY) or [] if x.get("released") or not x.get("unjudged")]
    if kept:
        meta[KEY] = kept
    else:
        meta.pop(KEY, None)


def drop(meta, findings, review):
    """這次審稿的意見判成照規則不收：移除這次才記的那幾筆。更早就擋過的留著等人。"""
    if KEY not in meta:
        return
    kept = [x for x in meta[KEY] if x.get("released") or x.get("review") != review or not any(same(x, f) for f in findings)]
    if kept:
        meta[KEY] = kept
    else:
        meta.pop(KEY)


def release(meta, note, at):
    """人看過了：關掉所有還開著的。回傳關掉幾條。"""
    items = open_items(meta)
    for x in items:
        x["released"] = {"at": at, "note": note}
    return len(items)


def label(item, findings, gate, review, fresh):
    """這條意見在這次審稿的狀態（AC-6）。只用題號對照，只給人看，不影響放行。
    findings：這次審稿的全部意見（篩選前）；gate：其中會擋的；review：這次 ai_review.json 的雜湊；fresh：這次審稿是不是最新的。"""
    if not fresh:
        return "審稿已過期，還沒重審"
    if item.get("review") == review:
        return "拿不準能不能收" if item.get("severity") == "info" else "這次擋下"      # 記成 info 的只有拿不準的（#421）
    mine = [f for f in findings if f.get("question_id") == item.get("question_id")]
    alike = [f for f in mine if f.get("category") == item.get("category")]
    if any(f in gate for f in alike):
        return "這次還是擋"
    if alike:
        top = max(alike, key=lambda f: _RANK.get(f.get("severity"), 0)).get("severity")
        if _RANK.get(top, 0) < _RANK.get(item.get("severity"), 0):
            return f"降級（{item.get('severity')} → {top}）"
        if item.get("severity") == "info":
            return "這次還是有提"
        return "照規則不收"                                    # 等級沒變卻不擋，只有這一種（declined）
    if mine:
        return f"改類別（{item.get('category')} → {'、'.join(dict.fromkeys(str(f.get('category')) for f in mine))}）"
    return "沒再報"


def changed_since(item, now):
    """擋下之後，稿子／plan／補答案改過沒有。now：現在的 basis_of。"""
    names = {"script": "稿子改過", "plan": "plan 換過，題目可能不同", "answer_fix": "補過答案"}
    basis = item.get("basis") or {}
    changed = [text for k, text in names.items() if basis.get(k) != now.get(k)]
    return "、".join(changed) or "擋下後內容沒改過"
