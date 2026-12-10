import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import type { StudentDashboardView } from "@/application/dashboard/studentDashboard";
import { StudentDashboard } from "./StudentDashboard";

const view: StudentDashboardView = {
  recommendation: {
    setId: "s1",
    title: "C18T1",
    questionCount: 40,
    reason: "new",
    bestPercent: null,
    bestBand: null,
  },
  notTakenCount: 3,
  attemptCount: 4,
  fullExams: { count: 2, averageBand: 7, bestBand: 7.5, latestBand: 6.5 },
  sectionPractice: { count: 2, averagePercent: 80, latest: { score: 8, total: 10 } },
  recent: [],
  weakTraps: [],
};

function render(v: StudentDashboardView = view) {
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="Asia/Taipei">
      <StudentDashboard view={v} />
    </NextIntlClientProvider>,
  );
}

const classesOf = (html: string, pattern: RegExp) =>
  [...html.matchAll(pattern)].map((m) => m[1].split(" "));

describe("StudentDashboard 手機版", () => {
  it("應該把每組三張成績卡在手機併成一張卡內三格，電腦照舊三張卡", () => {
    const groups = classesOf(render(), /<div class="(grid grid-cols-3 [^"]*)">/g);
    expect(groups).toHaveLength(2);
    for (const g of groups) {
      expect(g).toEqual(
        expect.arrayContaining([
          "max-sm:border",
          "max-sm:divide-x",
          "sm:col-span-3",
          "sm:gap-4",
        ]),
      );
    }
    const cards = classesOf(render(), /<div class="(min-w-0 [^"]*)">/g);
    expect(cards).toHaveLength(6);
    for (const c of cards) {
      expect(c).toEqual(expect.arrayContaining(["sm:border", "sm:p-5"]));
      expect(c).not.toContain("border");
    }
  });

  it("應該讓「還沒考」在手機排成一行，電腦照舊大數字卡", () => {
    const link =
      render()
        .match(/<a class="([^"]*)" href="\/exam">/)?.[1]
        .split(" ") ?? [];
    expect(link).toEqual(
      expect.arrayContaining(["flex", "min-h-11", "sm:block", "sm:p-6"]),
    );
    expect(render()).toMatch(/<p class="font-bold sm:mt-1 sm:text-5xl">3/);
  });
});
