import { describe, it, expect } from "vitest";
import { newExamsOf } from "./newExams";

const SEEN = new Date("2026-12-15T01:00:00Z");

describe("newExamsOf", () => {
  it("應該把規則送、還沒開考的標成新，還沒通知的列進氣泡", () => {
    const r = newExamsOf(
      [
        { setId: "a", source: "signup", notifiedAt: null },
        { setId: "b", source: "weekly", notifiedAt: SEEN },
      ],
      new Set(),
    );
    expect([...r.fresh].sort()).toEqual(["a", "b"]);
    expect(r.announce).toEqual(["a"]);
  });

  it("應該在開考過之後不再標新、也不報氣泡", () => {
    const r = newExamsOf(
      [
        { setId: "a", source: "signup", notifiedAt: null },
        { setId: "b", source: "weekly", notifiedAt: SEEN },
      ],
      new Set(["a", "b"]),
    );
    expect(r.fresh.size).toBe(0);
    expect(r.announce).toEqual([]);
  });

  it("應該在沒有規則送的考卷時什麼都不報", () => {
    const r = newExamsOf([], new Set(["x"]));
    expect(r.fresh.size).toBe(0);
    expect(r.announce).toEqual([]);
  });
});
