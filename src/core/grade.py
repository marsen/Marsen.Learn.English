from .answer import matches_answer


def grade(plan, user_answers):
    """評分與驗證共用 answer 的同一套比對。"""
    results = []
    for a in plan["answers"]:
        given = user_answers.get(a["question_id"]) or ""
        results.append({
            "question_id": a["question_id"], "given": given, "expected": a["answer"],
            "correct": matches_answer(a["answer_policy"], given, a), "type": a["type"], "trap": a["trap"],
        })

    def tally(key):
        out = {}
        for r in results:
            o = out.setdefault(r[key], {"correct": 0, "total": 0})
            o["total"] += 1
            if r["correct"]:
                o["correct"] += 1
        return out

    return {"total": sum(1 for r in results if r["correct"]), "results": results, "byType": tally("type"), "byTrap": tally("trap")}


def grade_answers(plan, answers):
    """給畫面用的批改結果：每題對錯、你寫的、正解，加上題號（照表格由上到下）。"""
    g = grade(plan, answers)
    return {
        "total": g["total"], "count": len(g["results"]),
        "results": [{"number": i + 1, "question_id": r["question_id"], "given": r["given"], "expected": r["expected"], "correct": r["correct"]} for i, r in enumerate(g["results"])],
    }
