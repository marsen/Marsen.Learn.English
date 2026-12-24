import { describe, it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import type { MonthlyStatsView } from "@/application/stats/getMonthlyStats";
import en from "../../../../messages/en.json";
import zh from "../../../../messages/zh-TW.json";
import { MonthlyStats } from "./MonthlyStats";

const render = (view: MonthlyStatsView, locale: "zh-TW" | "en" = "zh-TW") =>
  renderToStaticMarkup(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <MonthlyStats view={view} />
    </NextIntlClientProvider>,
  );

/** 表格每一列的字 */
const rowsOf = (html: string) =>
  [...html.matchAll(/<tr[^>]*>(.*?)<\/tr>/g)].map((tr) =>
    [...tr[1].matchAll(/<t[dh][^>]*>(.*?)<\/t[dh]>/g)].map((c) => c[1]),
  );

const month = {
  month: "2026-10",
  guestBrowsers: 4,
  loginSent: 9,
  loginUsed: 8,
  started: 6,
  submitted: 3,
  averageRate: 2 / 3,
  perfect: 1,
};
const set = {
  month: "2026-10",
  setId: "s1",
  title: "健身房",
  started: 5,
  submitted: 2,
  averageRate: 0.7,
  perfect: 1,
};

describe("MonthlyStats（#402）", () => {
  it("沒有月結資料時只有一句話，不畫空表", () => {
    const html = render({ months: [], sets: [] });
    expect(html).toContain("還沒有月結資料");
    expect(html).not.toContain("<table");
  });

  it("數字應該對到欄位；沒有人交卷顯示「—」；查不到名稱顯示編號", () => {
    const html = render({
      months: [month, { ...month, month: "2026-09", averageRate: null }],
      sets: [set, { ...set, setId: "s2", title: null, averageRate: null }],
    });
    expect(rowsOf(html)).toEqual([
      [
        "月份",
        "路人開考",
        "交卷",
        "不同瀏覽器",
        "平均得分率",
        "滿分次數",
        "登入碼寄出",
        "登入碼已使用",
      ],
      ["2026-10", "6", "3", "4", "66.7%", "1", "9", "8"],
      ["2026-09", "6", "3", "4", "—", "1", "9", "8"],
      ["月份", "考卷", "路人開考", "交卷", "平均得分率", "滿分次數"],
      ["2026-10", "健身房", "5", "2", "70%", "1"],
      ["2026-10", "s2", "5", "2", "—", "1"],
    ]);
    expect(html).toContain("包含考完才註冊的");
    expect(html).toContain("全空白的不算");
  });

  it("有月份但沒有考卷資料時，第二張表換成一句話", () => {
    const html = render({ months: [month], sets: [] });
    expect(html.match(/<table/g)).toHaveLength(1);
    expect(html).toContain("這些月份沒有路人作答");
  });

  it("英文介面應該是英文", () => {
    const html = render({ months: [month], sets: [set] }, "en");
    expect(html).toContain("Guest starts");
    expect(html).not.toContain("路人");
  });
});
