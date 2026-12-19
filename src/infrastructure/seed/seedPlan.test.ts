import { describe, expect, it } from "vitest";
import { planSeed, SEED_EXAM_COUNT, type SeedCandidate } from "./seedPlan";

const c = (title: string, problems: string[] = []): SeedCandidate => ({
  dir: `/x/${title}`,
  setId: title.toLowerCase().replace(/\s/g, "-"),
  title,
  problems,
});
const tests = (n: number) =>
  Array.from({ length: n }, (_, i) => c(`Test ${String(i + 1).padStart(3, "0")}`));

describe("planSeed：挑 dev 種子資料的完整考卷", () => {
  it("照標題排序，取前 6 份", () => {
    const plan = planSeed([...tests(15)].reverse());
    expect(plan.ok).toBe(true);
    if (!plan.ok) return;
    expect(plan.picks.map((p) => p.title)).toEqual([
      "Test 001",
      "Test 002",
      "Test 003",
      "Test 004",
      "Test 005",
      "Test 006",
      "Test 007",
    ]);
  });

  it("第 1 份公開＋合格，第 2～6 份上架＋合格，第 7 份上架＋待審", () => {
    const plan = planSeed(tests(9));
    if (!plan.ok) throw new Error(plan.reason);
    expect(plan.picks.map((p) => [p.status, p.access])).toEqual([
      ["approved", "public"],
      ...Array(5).fill(["approved", "members"]),
      ["pending_review", "members"],
    ]);
  });

  it("不合格的跳過並列出原因，往後補", () => {
    const list = tests(9);
    list[1] = c("Test 002", ['{"code":"audioMismatch"}']);
    const plan = planSeed(list);
    if (!plan.ok) throw new Error(plan.reason);
    expect(plan.picks.map((p) => p.title)).not.toContain("Test 002");
    expect(plan.picks.at(-1)?.title).toBe("Test 008");
    expect(plan.skipped.map((s) => s.title)).toEqual(["Test 002"]);
  });

  it("合格的不夠 7 份就失敗，寫出份數", () => {
    const list = tests(7);
    list[0] = c("Test 001", ["壞掉"]);
    const plan = planSeed(list);
    expect(plan.ok).toBe(false);
    if (plan.ok) return;
    expect(plan.reason).toContain("6 份");
    expect(plan.skipped).toHaveLength(1);
  });

  it("測試學生擁有第 2、3 份；擁有＋註冊送 3 份仍小於可解鎖池（公開的不算）", () => {
    const plan = planSeed(tests(15));
    if (!plan.ok) throw new Error(plan.reason);
    expect(plan.studentHolds).toEqual(["test-002", "test-003"]);
    // 擁有的都是上架的（在池裡）
    for (const id of plan.studentHolds)
      expect(plan.picks.find((p) => p.setId === id)?.access).toBe("members");
    const listed = plan.picks.filter((p) => p.access === "members").length;
    expect(listed).toBe(SEED_EXAM_COUNT - 1);
    expect(plan.studentHolds.length + 3).toBeLessThan(listed);
  });

  it("同樣的輸入挑出同樣的結果（可重複）", () => {
    expect(planSeed(tests(15))).toEqual(planSeed([...tests(15)].reverse()));
  });
});
