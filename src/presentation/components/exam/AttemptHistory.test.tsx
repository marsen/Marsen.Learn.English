import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import enMessages from "../../../../messages/en.json";
import type { AttemptRecord } from "@/application/exam/examResult";
import { AttemptHistory } from "./AttemptHistory";

const record: AttemptRecord = {
  attemptId: "a1",
  setId: "s1",
  title: "Cambridge 18 Test 1",
  submittedAt: new Date("2026-10-23T06:05:09Z"),
  score: 38,
  total: 40,
  band: 8.5,
};

function render(records: AttemptRecord[], locale: "zh-TW" | "en" = "zh-TW") {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? enMessages : messages}
      timeZone="UTC"
    >
      <AttemptHistory records={records} />
    </NextIntlClientProvider>,
  );
}

/** 手機版是 md:hidden 的清單，電腦版是 hidden md:block 包著的表格 */
const mobileOf = (html: string) =>
  html.slice(0, html.indexOf('<div class="hidden md:block">'));
const desktopOf = (html: string) =>
  html.slice(html.indexOf('<div class="hidden md:block">'));

describe("AttemptHistory 手機版", () => {
  it("應該一筆一張卡，整張卡是連到成績的連結", () => {
    const mobile = mobileOf(render([record]));
    expect(mobile).toMatch(/^<ul class="[^"]*md:hidden/);
    const card = mobile.match(/<a href="\/exam\/result\/a1"[^>]*>(.*?)<\/a>/)?.[1] ?? "";
    expect(card).toContain("Cambridge 18 Test 1");
    expect(card).toContain("38<!-- --> / <!-- -->40");
    expect(card).toContain("8.5 級分");
  });

  it("伺服器畫面不應該顯示時間，日期位置先放骨架（等瀏覽器時區）", () => {
    const mobile = mobileOf(render([record]));
    expect(mobile).toContain("skeleton");
    expect(mobile).not.toContain("10/23");
  });

  it("應該在電腦維持表格，表格在手機藏起來", () => {
    const html = render([record]);
    const desktop = html.slice(html.indexOf('<div class="hidden md:block">'));
    expect(desktop).toContain("<table");
    expect(desktop).toContain(messages.history.colSubmitted);
    expect(desktop).toContain('href="/exam/result/a1"');
  });

  it("應該在沒有紀錄時只顯示空白提示", () => {
    const html = render([]);
    expect(html).not.toContain("<table");
    expect(html).not.toContain("<ul");
  });
});

describe("AttemptHistory 電腦版日期", () => {
  it("伺服器畫面不應該顯示時間，中英文都先放骨架", () => {
    for (const locale of ["zh-TW", "en"] as const) {
      const desktop = desktopOf(render([record], locale));
      expect(desktop).toContain("skeleton");
      expect(desktop).not.toContain("2026");
      expect(desktop).not.toContain("下午");
    }
  });
});
