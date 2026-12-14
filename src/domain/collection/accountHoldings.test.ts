import { describe, expect, it } from "vitest";
import { holdingsByAccount, type HeldExam } from "./accountHoldings";

const held = (over: Partial<HeldExam>): HeldExam => ({
  accountId: "a",
  setId: "s1",
  title: "Set 1",
  source: "signup",
  acquiredAt: new Date("2026-12-10T00:00:00Z"),
  ...over,
});

describe("每個帳號擁有的考卷", () => {
  it("應該依帳號分開，算出份數與各來源份數", () => {
    const m = holdingsByAccount([
      held({ setId: "s1", source: "signup" }),
      held({ setId: "s2", source: "signup" }),
      held({ setId: "s3", source: "weekly" }),
      held({ accountId: "b", setId: "s1", source: "legacy" }),
    ]);
    expect(m.get("a")?.total).toBe(3);
    expect(m.get("a")?.bySource).toEqual({ signup: 2, weekly: 1 });
    expect(m.get("b")?.total).toBe(1);
    expect(m.get("b")?.bySource).toEqual({ legacy: 1 });
  });

  it("沒擁有的帳號不在結果裡", () => {
    expect(holdingsByAccount([]).size).toBe(0);
  });

  it("應該照拿到的時間排，早的在前；同時拿到的照編號", () => {
    const m = holdingsByAccount([
      held({ setId: "late", acquiredAt: new Date("2026-12-14T00:00:00Z") }),
      held({ setId: "b" }),
      held({ setId: "a" }),
    ]);
    expect(m.get("a")?.exams.map((e) => e.setId)).toEqual(["a", "b", "late"]);
  });

  it("每份考卷不帶帳號編號，保留標題、來源、拿到時間", () => {
    const m = holdingsByAccount([held({ title: null })]);
    expect(m.get("a")?.exams).toEqual([
      {
        setId: "s1",
        title: null,
        source: "signup",
        acquiredAt: new Date("2026-12-10T00:00:00Z"),
      },
    ]);
  });
});
