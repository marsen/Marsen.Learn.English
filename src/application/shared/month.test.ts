import { describe, it, expect } from "vitest";
import { monthOf, monthRange, shiftMonth, startOfMonth } from "./month";

describe("month（依使用者時區切月份）", () => {
  it("台灣時間：月初與月份應該照 UTC+8 算", () => {
    expect(
      startOfMonth(new Date("2026-10-21T09:00:00Z"), "Asia/Taipei").toISOString(),
    ).toBe("2026-09-30T16:00:00.000Z");
    // UTC 還是 10/31，台灣已經是 11/1
    const late = new Date("2026-10-31T17:00:00Z");
    expect(startOfMonth(late, "Asia/Taipei").toISOString()).toBe(
      "2026-10-31T16:00:00.000Z",
    );
    expect(monthOf(late, "Asia/Taipei")).toBe("2026-11");
  });

  it("同一個時間點，不同時區可能是不同月份", () => {
    const t = new Date("2026-11-01T02:00:00Z");
    expect(monthOf(t, "Asia/Taipei")).toBe("2026-11");
    expect(monthOf(t, "UTC")).toBe("2026-11");
    // 紐約還是 10/31 晚上
    expect(monthOf(t, "America/New_York")).toBe("2026-10");
    expect(startOfMonth(t, "America/New_York").toISOString()).toBe(
      "2026-10-01T04:00:00.000Z",
    );
  });

  it("應該算出一個月在該時區的範圍", () => {
    expect(monthRange("2026-12", "Asia/Taipei")).toEqual({
      from: new Date("2026-11-30T16:00:00.000Z"),
      to: new Date("2026-12-31T16:00:00.000Z"),
    });
    expect(monthRange("2026-12", "UTC")).toEqual({
      from: new Date("2026-12-01T00:00:00.000Z"),
      to: new Date("2027-01-01T00:00:00.000Z"),
    });
  });

  it("跨日光節約的月份，頭尾應該各用當時的時差", () => {
    // 紐約 2026-03-08 開始夏令時間：3/1 是 UTC-5，4/1 是 UTC-4
    expect(monthRange("2026-03", "America/New_York")).toEqual({
      from: new Date("2026-03-01T05:00:00.000Z"),
      to: new Date("2026-04-01T04:00:00.000Z"),
    });
    // 倫敦 10/25 結束夏令時間：10/1 是 UTC+1，11/1 是 UTC+0
    expect(monthRange("2026-10", "Europe/London")).toEqual({
      from: new Date("2026-09-30T23:00:00.000Z"),
      to: new Date("2026-11-01T00:00:00.000Z"),
    });
  });

  it("月份格式不對應該回傳 null", () => {
    expect(monthRange("2026-13", "Asia/Taipei")).toBeNull();
    expect(monthRange("abc", "Asia/Taipei")).toBeNull();
  });

  it("應該能跨年移動月份", () => {
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
  });
});
