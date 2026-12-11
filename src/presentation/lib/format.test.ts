import { describe, it, expect } from "vitest";
import { formatDateTime, formatDay, formatTime } from "./format";

const t = "2026-10-23T06:05:00Z";

describe("formatDateTime（MM/DD HH:mm，24 小時制）", () => {
  it("應該換成台北時間", () => {
    expect(formatDateTime(new Date(t), "Asia/Taipei")).toBe("10/23 14:05");
  });

  it("應該換成倫敦時間（夏令時間）", () => {
    expect(formatDateTime(new Date(t), "Europe/London")).toBe("10/23 07:05");
  });

  it("應該換成紐約時間", () => {
    expect(formatDateTime(new Date(t), "America/New_York")).toBe("10/23 02:05");
  });

  it("應該在跨日時顯示當地的日期", () => {
    expect(formatDateTime("2026-10-24T03:00:00Z", "America/Los_Angeles")).toBe(
      "10/23 20:00",
    );
  });

  it("應該接受 ISO 字串", () => {
    expect(formatDateTime(t, "Asia/Taipei")).toBe("10/23 14:05");
  });

  it("午夜應該是 00 不是 24", () => {
    expect(formatDateTime("2026-01-05T16:00:00Z", "Asia/Taipei")).toBe("01/06 00:00");
  });

  it("不應該有年份、秒或上午下午", () => {
    const s = formatDateTime("2026-10-23T06:05:09Z", "Asia/Taipei");
    expect(s).toBe("10/23 14:05");
  });
});

describe("formatDay（MM/DD）", () => {
  it("應該用當地時區的日期", () => {
    expect(formatDay("2026-10-24T03:00:00Z", "America/Los_Angeles")).toBe("10/23");
    expect(formatDay("2026-10-24T03:00:00Z", "Asia/Taipei")).toBe("10/24");
  });
});

describe("formatTime", () => {
  it("應該依 format 選格式", () => {
    expect(formatTime(t, "Asia/Taipei", "dateTime")).toBe("10/23 14:05");
    expect(formatTime(t, "Asia/Taipei", "day")).toBe("10/23");
  });
});
