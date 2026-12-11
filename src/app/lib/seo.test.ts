import { describe, it, expect } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import {
  INDEXABLE_PAGES,
  languageAlternates,
  robotsRules,
  seoMetadata,
  sitemapEntries,
} from "./seo";

const SITE = "https://listen.example.com";

describe("languageAlternates", () => {
  it("應該列出每種語言的網址和 x-default（不帶語言）", () => {
    expect(languageAlternates(SITE, "/exam")).toEqual({
      "zh-TW": "https://listen.example.com/zh-TW/exam",
      en: "https://listen.example.com/en/exam",
      "x-default": "https://listen.example.com/exam",
    });
    expect(languageAlternates(SITE, "/")).toEqual({
      "zh-TW": "https://listen.example.com/zh-TW",
      en: "https://listen.example.com/en",
      "x-default": "https://listen.example.com/",
    });
  });
});

describe("seoMetadata", () => {
  const meta = seoMetadata({
    siteUrl: SITE,
    locale: "zh-TW",
    path: "/exam",
    title: "考卷",
    description: "說明",
    siteName: "多練",
  });

  it("應該可收錄", () => {
    expect(meta.robots).toEqual({ index: true, follow: true });
  });

  it("canonical 應該是這個語言自己的網址，並附上 hreflang", () => {
    expect(meta.alternates?.canonical).toBe("https://listen.example.com/zh-TW/exam");
    expect(meta.alternates?.languages).toEqual(languageAlternates(SITE, "/exam"));
  });

  it("Open Graph 和 Twitter card 應該用這個語言的標題、說明", () => {
    expect(meta.openGraph).toMatchObject({
      type: "website",
      url: "https://listen.example.com/zh-TW/exam",
      siteName: "多練",
      title: "考卷",
      description: "說明",
      locale: "zh_TW",
      alternateLocale: ["en"],
    });
    expect(meta.twitter).toEqual({ card: "summary", title: "考卷", description: "說明" });
  });
});

describe("sitemapEntries", () => {
  it("應該每個路徑每種語言一筆，各自帶上所有語言的網址", () => {
    const entries = sitemapEntries(SITE, ["/", "/exam/s1-public"]);
    expect(entries.map((e) => e.url)).toEqual([
      "https://listen.example.com/zh-TW",
      "https://listen.example.com/en",
      "https://listen.example.com/zh-TW/exam/s1-public",
      "https://listen.example.com/en/exam/s1-public",
    ]);
    expect(entries[3].alternates?.languages).toEqual(
      languageAlternates(SITE, "/exam/s1-public"),
    );
  });
});

describe("robotsRules", () => {
  it("應該允許全部、擋後台和錄音，並附 sitemap 網址", () => {
    expect(robotsRules(SITE)).toEqual({
      rules: {
        userAgent: "*",
        allow: "/",
        disallow: ["/*/admin", "/admin/", "/exam/*/audio"],
      },
      sitemap: "https://listen.example.com/sitemap.xml",
    });
  });
});

/** src/app/[locale] 底下每個 page.tsx 對應的路徑（"/exam/[setId]"） */
function pages(dir = "src/app/[locale]"): { route: string; src: string }[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return pages(path);
    if (name !== "page.tsx") return [];
    const route = "/" + relative("src/app/[locale]", dir);
    return [{ route: route === "/" ? "/" : route, src: readFileSync(path, "utf8") }];
  });
}

describe("哪些頁面可以被收錄", () => {
  const all = pages();

  it("應該找得到頁面（掃描本身沒壞）", () => {
    expect(all.length).toBeGreaterThanOrEqual(12);
    for (const p of INDEXABLE_PAGES) expect(all.map((x) => x.route)).toContain(p);
  });

  it("可收錄的頁面應該用 seoMetadata（canonical、hreflang、Open Graph）", () => {
    const indexable = all.filter((p) =>
      (INDEXABLE_PAGES as readonly string[]).includes(p.route),
    );
    expect(
      indexable.filter((p) => !/\bseoMetadata\(/.test(p.src)).map((p) => p.route),
    ).toEqual([]);
  });

  it("其他頁面應該都寫 noindex（後台、登入、成績、考試紀錄、工作室）", () => {
    const others = all.filter(
      (p) => !(INDEXABLE_PAGES as readonly string[]).includes(p.route),
    );
    expect(
      others
        .filter((p) => !/robots:\s*\{\s*index:\s*false/.test(p.src))
        .map((p) => p.route),
    ).toEqual([]);
  });
});
