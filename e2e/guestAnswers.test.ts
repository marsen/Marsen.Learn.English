import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseSetJson } from "@/application/examSet/parseSetJson";
import { guestPlan } from "./guestAnswers";

// 出題工具實際產出的完整考卷（四段 40 題），轉成資料庫裡存的形狀（答案卡、題目卷）
const raw = JSON.parse(
  readFileSync(new URL("../tests/fixtures/exam.sample.json", import.meta.url), "utf8"),
);
const parsed = parseSetJson(raw);
if (!parsed.ok) throw new Error("fixture 應該是合格的完整考卷");
const { answers, paper } = parsed.bundle;

describe("guestPlan：路人主線要填的答案與預期分數", () => {
  it("四段各一頁，題號接續、40 題都有", () => {
    const plan = guestPlan(answers, paper);
    expect(plan.pages.map((p) => p.section)).toEqual([1, 2, 3, 4]);
    expect(plan.pages.flatMap((p) => p.fills.map((f) => f.number))).toEqual(
      Array.from({ length: 40 }, (_, i) => i + 1),
    );
  });

  it("題號 4 的倍數填錯，其他填對：預期 30/40（用網站的 grade 算）", () => {
    expect(guestPlan(answers, paper).expected).toEqual({ score: 30, total: 40 });
  });

  it("選擇題填錯時換成另一個字母，填空題填 wrong", () => {
    const fills = guestPlan(answers, paper).pages.flatMap((p) => p.fills);
    for (const f of fills.filter((f) => f.number % 4 === 0)) {
      if (f.letter) expect(["A", "B"]).toContain(f.value);
      else expect(f.value).toBe("wrong");
    }
    // 這份考卷三種題型都有：填空、單選、配對（字母題）
    expect(fills.some((f) => f.letter)).toBe(true);
    expect(fills.some((f) => !f.letter)).toBe(true);
  });

  it("不是完整考卷就報錯（spec 會停在這裡，不是填錯地方）", () => {
    expect(() => guestPlan(answers, {})).toThrow("不是完整考卷");
  });
});
