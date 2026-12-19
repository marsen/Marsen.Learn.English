import type { JsonObject } from "@/domain/examSet/examSet";
import { sectionRangesOf } from "@/domain/examSet/fullExam";
import { grade, type AnswerKeyEntry } from "@/domain/exam/grading";
import { parseAnswerKey } from "@/application/examSet/answerKey";

/**
 * 路人主線（#378、#384）要填什麼、成績該是多少：純函式，從資料庫讀出的答案卡和題目卷算，不寫死答案。
 * 規則：題號是 4 的倍數的填錯，其他填標準答案（每段都有對有錯，40 題 → 30 對 10 錯）。
 * 填錯的寫法：選擇題（答案規則 letter）換一個一定有的字母（A↔B），其他填 "wrong"。
 * 預期分數用網站同一個 grade 算，不自己數。
 */

/** 一題要怎麼填：letter＝單選鈕或下拉選單（值是字母），否則是填空 */
export type GuestFill = {
  questionId: string;
  number: number;
  value: string;
  letter: boolean;
};

/** 一段（翻一頁）要填的題目 */
export type GuestPage = { section: number; fills: GuestFill[] };

export type GuestPlan = {
  pages: GuestPage[];
  expected: { score: number; total: number };
};

const wrongOf = (e: AnswerKeyEntry) =>
  e.policy === "letter" ? (e.answer.trim().toUpperCase() === "A" ? "B" : "A") : "wrong";

export function guestPlan(answers: JsonObject, paper: JsonObject): GuestPlan {
  const key = parseAnswerKey(answers);
  if (!key.ok) throw new Error(`答案卡格式不對：${JSON.stringify(key.problems)}`);
  const ranges = sectionRangesOf(paper);
  if (ranges.length === 0) throw new Error("公開考卷不是完整考卷（題目卷沒有段）");
  const fills: GuestFill[] = key.entries.map((e, i) => {
    const number = i + 1;
    return {
      questionId: e.questionId,
      number,
      value: number % 4 === 0 ? wrongOf(e) : e.answer,
      letter: e.policy === "letter",
    };
  });
  const graded = grade(
    key.entries,
    Object.fromEntries(fills.map((f) => [f.questionId, f.value])),
  );
  return {
    pages: ranges.map((r) => ({
      section: r.section,
      fills: fills.filter((f) => f.number >= r.first && f.number <= r.last),
    })),
    expected: { score: graded.score, total: graded.total },
  };
}
