import { describe, it, expect } from "vitest";
import { safeRedirectPath } from "./safeRedirect";

describe("safeRedirectPath", () => {
  it("應該接受站內路徑，原樣回傳", () => {
    expect(safeRedirectPath("/admin")).toBe("/admin");
    expect(safeRedirectPath("/admin/sets/abc-123")).toBe("/admin/sets/abc-123");
    expect(safeRedirectPath("/exam/history?page=2#top")).toBe("/exam/history?page=2#top");
    expect(safeRedirectPath("/admin/sets/%E9%A1%8C%E7%B5%84")).toBe(
      "/admin/sets/%E9%A1%8C%E7%B5%84",
    );
  });

  it("不是字串或空字串應該不收", () => {
    expect(safeRedirectPath(null)).toBeNull();
    expect(safeRedirectPath(undefined)).toBeNull();
    expect(safeRedirectPath(123)).toBeNull();
    expect(safeRedirectPath("")).toBeNull();
  });

  it("不是以 / 開頭的應該不收（相對路徑、任何 scheme）", () => {
    expect(safeRedirectPath("admin")).toBeNull();
    expect(safeRedirectPath("https://evil.com")).toBeNull();
    expect(safeRedirectPath("http://evil.com/admin")).toBeNull();
    expect(safeRedirectPath("javascript:alert(1)")).toBeNull();
    expect(safeRedirectPath("data:text/html,hi")).toBeNull();
    expect(safeRedirectPath(" /admin")).toBeNull();
  });

  it("協定相對網址 // 和 /\\ 應該不收", () => {
    expect(safeRedirectPath("//evil.com")).toBeNull();
    expect(safeRedirectPath("///evil.com")).toBeNull();
    expect(safeRedirectPath("/\\evil.com")).toBeNull();
    expect(safeRedirectPath("/admin\\..\\\\evil.com")).toBeNull();
  });

  it("網址編碼繞道應該不收", () => {
    expect(safeRedirectPath("/%2Fevil.com")).toBeNull();
    expect(safeRedirectPath("/%2fevil.com")).toBeNull();
    expect(safeRedirectPath("%2F%2Fevil.com")).toBeNull();
    expect(safeRedirectPath("/%5Cevil.com")).toBeNull();
    expect(safeRedirectPath("/admin/%5c")).toBeNull();
    expect(safeRedirectPath("/%252F%252Fevil.com")).toBeNull();
    expect(safeRedirectPath("/%25252F%25252Fevil.com")).toBeNull();
    expect(safeRedirectPath("/%E0%A4%A")).toBeNull();
  });

  it("含控制字元應該不收", () => {
    expect(safeRedirectPath("/\t/evil.com")).toBeNull();
    expect(safeRedirectPath("/\n/evil.com")).toBeNull();
    expect(safeRedirectPath("/admin\r\nSet-Cookie:x")).toBeNull();
    expect(safeRedirectPath("/admin\u0000")).toBeNull();
    expect(safeRedirectPath("/%09/evil.com")).toBeNull();
    expect(safeRedirectPath("/admin%0d%0a")).toBeNull();
  });

  it("登入頁自己應該不收（避免繞圈）", () => {
    expect(safeRedirectPath("/login")).toBeNull();
    expect(safeRedirectPath("/login?redirect=/admin")).toBeNull();
    expect(safeRedirectPath("/en/login")).toBeNull();
    expect(safeRedirectPath("/zh-TW/login?redirect=/admin")).toBeNull();
  });

  it("帶語言的站內路徑應該照收（#360）", () => {
    expect(safeRedirectPath("/en/admin/sets")).toBe("/en/admin/sets");
    expect(safeRedirectPath("/zh-TW/exam/abc")).toBe("/zh-TW/exam/abc");
  });

  it("太長應該不收", () => {
    expect(safeRedirectPath("/" + "a".repeat(2048))).toBeNull();
  });
});
