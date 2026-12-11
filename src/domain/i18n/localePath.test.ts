import { describe, it, expect } from "vitest";
import { localeOfPath, stripLocale, withLocale } from "./localePath";

describe("localeOfPath", () => {
  it("應該認出路徑第一段的語言", () => {
    expect(localeOfPath("/en")).toBe("en");
    expect(localeOfPath("/zh-TW/exam/abc")).toBe("zh-TW");
    expect(localeOfPath("/en?x=1")).toBe("en");
  });

  it("第一段不是語言應該回傳 null", () => {
    expect(localeOfPath("/")).toBeNull();
    expect(localeOfPath("/exam")).toBeNull();
    expect(localeOfPath("/english/exam")).toBeNull();
    expect(localeOfPath("/zh-tw/exam")).toBeNull();
    expect(localeOfPath("/ja/exam")).toBeNull();
  });
});

describe("stripLocale", () => {
  it("應該拿掉開頭的語言", () => {
    expect(stripLocale("/en/exam")).toBe("/exam");
    expect(stripLocale("/zh-TW/admin/sets/1")).toBe("/admin/sets/1");
    expect(stripLocale("/en")).toBe("/");
    expect(stripLocale("/en/")).toBe("/");
  });

  it("沒有語言應該原樣回傳", () => {
    expect(stripLocale("/exam")).toBe("/exam");
    expect(stripLocale("/")).toBe("/");
    expect(stripLocale("/english")).toBe("/english");
  });
});

describe("withLocale", () => {
  it("應該在站內路徑前面加上語言", () => {
    expect(withLocale("/", "en")).toBe("/en");
    expect(withLocale("/exam", "zh-TW")).toBe("/zh-TW/exam");
    expect(withLocale("/exam/result/a1", "en")).toBe("/en/exam/result/a1");
  });

  it("應該保留查詢字串和 #", () => {
    expect(withLocale("/admin/sets?deleted=1", "en")).toBe("/en/admin/sets?deleted=1");
    expect(withLocale("/exam/history?page=2#top", "zh-TW")).toBe(
      "/zh-TW/exam/history?page=2#top",
    );
    expect(withLocale("/?x=1", "en")).toBe("/en?x=1");
  });

  it("已經有語言應該換掉，不疊兩層", () => {
    expect(withLocale("/en/exam", "zh-TW")).toBe("/zh-TW/exam");
    expect(withLocale("/zh-TW", "en")).toBe("/en");
    expect(withLocale("/en/exam", "en")).toBe("/en/exam");
  });

  it("不是站內路徑應該原樣回傳", () => {
    expect(withLocale("#demo", "en")).toBe("#demo");
    expect(withLocale("mailto:a@b.c", "en")).toBe("mailto:a@b.c");
    expect(withLocale("https://evil.com/x", "en")).toBe("https://evil.com/x");
    expect(withLocale("//evil.com", "en")).toBe("//evil.com");
    expect(withLocale("/\\evil.com", "en")).toBe("/\\evil.com");
    expect(withLocale("", "en")).toBe("");
  });
});
