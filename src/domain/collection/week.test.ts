import { describe, it, expect } from "vitest";
import { nextWeekStartOf, weekKeyOf, weekStartOf } from "./week";

/** 台灣時間 → Date */
const tw = (iso: string) => new Date(`${iso}+08:00`);

describe("一週（台灣時間星期一 00:00 起）", () => {
  it("應該把星期一 00:00 算成這週的開始", () => {
    expect(weekStartOf(tw("2026-12-14T00:00:00"))).toEqual(tw("2026-12-14T00:00:00"));
    expect(weekKeyOf(tw("2026-12-14T00:00:00"))).toBe("2026-12-14");
  });

  it("應該把星期日 23:59 算成上一週（台灣時間，不是 UTC）", () => {
    expect(weekKeyOf(tw("2026-12-13T23:59:59"))).toBe("2026-12-07");
    // UTC 已經是星期日 16:00，台灣是星期一 00:00
    expect(weekKeyOf(new Date("2026-12-13T16:00:00Z"))).toBe("2026-12-14");
  });

  it("應該讓同一週裡每一刻的鍵都一樣", () => {
    for (const day of ["14", "15", "16", "17", "18", "19", "20"])
      expect(weekKeyOf(tw(`2026-12-${day}T12:00:00`))).toBe("2026-12-14");
  });

  it("應該跨年也照星期一切", () => {
    expect(weekKeyOf(tw("2027-01-01T10:00:00"))).toBe("2026-12-28");
    expect(weekKeyOf(tw("2027-01-04T00:00:00"))).toBe("2027-01-04");
  });

  it("應該算出下一週的開始", () => {
    expect(nextWeekStartOf(tw("2026-12-15T09:30:00"))).toEqual(tw("2026-12-21T00:00:00"));
    expect(nextWeekStartOf(tw("2026-12-14T00:00:00"))).toEqual(tw("2026-12-21T00:00:00"));
  });
});
