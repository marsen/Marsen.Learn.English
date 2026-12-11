import { describe, it, expect } from "vitest";
import { readTimeZoneCookie } from "./TimeZoneCookie";

describe("readTimeZoneCookie", () => {
  it("應該從 document.cookie 找出時區", () => {
    expect(readTimeZoneCookie("locale=zh-TW; tz=Asia/Taipei; session=abc")).toBe(
      "Asia/Taipei",
    );
    expect(readTimeZoneCookie("tz=America/New_York")).toBe("America/New_York");
  });

  it("沒有時區 cookie 應該回傳 null", () => {
    expect(readTimeZoneCookie("")).toBeNull();
    expect(readTimeZoneCookie("locale=en; tzx=UTC")).toBeNull();
  });
});
