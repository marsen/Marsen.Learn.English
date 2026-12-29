import { describe, it, expect } from "vitest";
import { readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { routeForLocale, UNLOCALIZED_PATHS } from "./localeProxy";

const route = (pathname: string, cookie: string | null = null, acceptLanguage = "") =>
  routeForLocale({ pathname, cookie, acceptLanguage });

describe("routeForLocale", () => {
  it("網址已經帶語言應該交給 next-intl", () => {
    expect(route("/en")).toEqual({ kind: "localized" });
    expect(route("/zh-TW/exam/abc")).toEqual({ kind: "localized" });
    expect(route("/en/admin/sets", "zh-TW")).toEqual({ kind: "localized" });
  });

  it("沒帶語言應該導到 cookie 選過的語言", () => {
    expect(route("/exam", "zh-TW", "en-US")).toEqual({
      kind: "redirect",
      pathname: "/zh-TW/exam",
    });
    expect(route("/", "en", "zh-TW")).toEqual({ kind: "redirect", pathname: "/en" });
  });

  it("沒有 cookie 應該看瀏覽器語言，都不認得就英文", () => {
    expect(route("/exam/history", null, "zh-CN,zh;q=0.9")).toEqual({
      kind: "redirect",
      pathname: "/zh-TW/exam/history",
    });
    expect(route("/login", null, "ja-JP")).toEqual({
      kind: "redirect",
      pathname: "/en/login",
    });
    expect(route("/admin/sets/abc", null, null as unknown as string)).toEqual({
      kind: "redirect",
      pathname: "/en/admin/sets/abc",
    });
  });

  it("// 開頭的怪路徑應該導到站內、不會導回自己繞圈", () => {
    expect(route("//evil.com", "en")).toEqual({
      kind: "redirect",
      pathname: "/en//evil.com",
    });
    expect(route("/\\evil.com", "en")).toEqual({
      kind: "redirect",
      pathname: "/en/\\evil.com",
    });
  });

  it("錄音、工作室錄音片段這些 route handler 應該不碰", () => {
    expect(route("/exam/s1-a/audio")).toEqual({ kind: "skip" });
    expect(route("/exam/result/a1/audio")).toEqual({ kind: "skip" });
    expect(route("/admin/sets/s1-a/audio")).toEqual({ kind: "skip" });
    expect(route("/admin/sets/s1-a/edit/audio")).toEqual({ kind: "skip" });
    expect(route("/admin/sets/s1-a/edit/takes/q1/2")).toEqual({ kind: "skip" });
  });

  it("Google 登入導回來的網址應該不碰（要跟登記在 Google 的完全一樣）", () => {
    expect(route("/auth/google/callback")).toEqual({ kind: "skip" });
    expect(route("/auth/google/callback/x").kind).toBe("redirect");
  });

  it("邀請連結應該不碰（由 route handler 導到訪客語言的登入頁）", () => {
    expect(route("/invite/abcDEF012_-z", "en")).toEqual({ kind: "skip" });
    expect(route("/invite/a/b").kind).toBe("redirect");
  });

  it("名字像 route handler 的頁面應該照樣導向", () => {
    expect(route("/exam/audio").kind).toBe("redirect");
    expect(route("/exam/result/a1").kind).toBe("redirect");
    expect(route("/exam/result/a1/audio/x").kind).toBe("redirect");
    expect(route("/admin/sets/s1-a/edit").kind).toBe("redirect");
  });
});

/** src/app 底下所有 route.ts，換成一個範例網址（[setId] → x1） */
function routeHandlerUrls(dir = "src/app"): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return routeHandlerUrls(path);
    if (name !== "route.ts") return [];
    return ["/" + relative("src/app", dir).replace(/\[[^\]]+\]/g, "x1")];
  });
}

describe("route handler 都不帶語言", () => {
  const urls = routeHandlerUrls();

  it("應該找得到 route handler（掃描本身沒壞）", () => {
    expect(urls.length).toBeGreaterThanOrEqual(4);
  });

  it("[locale] 底下應該沒有 route handler（錄音的網址不帶語言）", () => {
    expect(urls.filter((u) => u.startsWith("/x1/"))).toEqual([]);
  });

  it("每個 route handler 都應該在 proxy 的跳過清單裡", () => {
    expect(urls.filter((u) => !UNLOCALIZED_PATHS.some((p) => p.test(u)))).toEqual([]);
  });
});
