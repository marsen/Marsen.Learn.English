import { describe, it, expect } from "vitest";
import { FALLBACK_TIME_ZONE, isTimeZone, resolveTimeZone } from "./timeZone";

describe("timeZone", () => {
  it("應該認得 IANA 時區名稱", () => {
    expect(isTimeZone("Asia/Taipei")).toBe(true);
    expect(isTimeZone("America/New_York")).toBe(true);
    expect(isTimeZone("UTC")).toBe(true);
  });

  it("不認得的名稱、空字串、不是字串都不算時區", () => {
    expect(isTimeZone("Mars/Olympus")).toBe(false);
    expect(isTimeZone("")).toBe(false);
    expect(isTimeZone(undefined)).toBe(false);
    expect(isTimeZone(8)).toBe(false);
  });

  it("cookie 有認得的時區就用它", () => {
    expect(resolveTimeZone("Europe/London")).toBe("Europe/London");
  });

  it("沒有 cookie 或時區不認得時，應該用台灣時間", () => {
    expect(FALLBACK_TIME_ZONE).toBe("Asia/Taipei");
    expect(resolveTimeZone(undefined)).toBe("Asia/Taipei");
    expect(resolveTimeZone(null)).toBe("Asia/Taipei");
    expect(resolveTimeZone("not/a-zone")).toBe("Asia/Taipei");
  });
});
