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
  nextGrant: null,
  attemptCount: 4,
  fullExams: { count: 2, averageBand: 7, bestBand: 7.5, latestBand: 6.5 },
  sectionPractice: { count: 2, averagePercent: 80, latest: { score: 8, total: 10 } },
  recent: [],
  weakTraps: [],
};

function render(v: StudentDashboardView = view) {
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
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

describe("StudentDashboard 每週送的提示（#370）", () => {
  it("應該在池子還有時說下一份新考卷什麼時候到", () => {
    const html = render({
      ...view,
      nextGrant: { kind: "next", at: new Date("2026-12-20T16:00:00Z") },
    });
    expect(html).toContain("下一份新考卷：");
    expect(html).toContain("送到");
  });

  it("應該在擁有全部時說新考卷上架後再送", () => {
    const html = render({ ...view, nextGrant: { kind: "allOwned" } });
    expect(html).toContain("已擁有全部考卷，新考卷上架後下週再送");
  });

  it("應該在一張都沒有時也提示", () => {
    const html = render({
      ...view,
      recommendation: null,
      nextGrant: { kind: "allOwned" },
    });
    expect(html).toContain("目前還沒有可以考的考卷");
    expect(html).toContain("已擁有全部考卷");
  });

  it("應該對沒有學生角色的帳號不提示", () => {
    const html = render();
    expect(html).not.toContain("下一份新考卷");
    expect(html).not.toContain("已擁有全部考卷");
  });
});

describe("StudentDashboard 推薦卡的「新」和出處（#385）", () => {
  const draw = (setId: string) =>
    renderToString(
      <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
        <StudentDashboard
          view={view}
          newExams={[{ setId, title: "C18T1", source: "weekly" }]}
        />
      </NextIntlClientProvider>,
    );

  it("應該在推薦的那份是「新」時，標題上面標怎麼來的（#388）", () => {
    const html = draw("s1");
    expect(html).toContain(">新</span>");
    expect(html).toMatch(
      /<span aria-hidden="true">📅<\/span><span>每週送<\/span>.*C18T1.*>新<\/span>/,
    );
  });

  it("應該在推薦的那份不是「新」時兩個都不顯示", () => {
    const html = draw("other");
    expect(html).not.toContain(">新</span>");
    expect(html).not.toContain("每週送");
  });
});
