import { describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import zh from "../../../../messages/zh-TW.json";
import en from "../../../../messages/en.json";
import type { NewExamsView } from "@/application/collection/newExams";
import { NewExamsBell, NewExamsBellView } from "./NewExamsBell";

vi.mock("next/navigation", () => ({ usePathname: () => "/exam" }));

const EXAMS: NewExamsView["exams"] = [
  { setId: "s1", title: "C18T1", source: "signup" },
  { setId: "s2", title: "C18T2", source: "perfect" },
];

function render(
  props: { unseen: number; open: boolean; exams?: typeof EXAMS },
  locale: "zh-TW" | "en" = "zh-TW",
) {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "en" ? en : zh}
      timeZone="UTC"
    >
      <NewExamsBellView
        exams={props.exams ?? EXAMS}
        unseen={props.unseen}
        open={props.open}
        onToggle={() => {}}
        onPick={() => {}}
      />
    </NextIntlClientProvider>,
  );
}

describe("NewExamsBellView（頂列新考卷通知）", () => {
  it("應該在有沒看過的新考卷時顯示紅點和數字", () => {
    const html = render({ unseen: 2, open: false });
    expect(html).toContain("bg-destructive");
    expect(html).toMatch(/>2<\/span>/);
    expect(html).toContain('aria-label="新考卷通知（2 份還沒看）"');
  });

  it("應該在都看過時不顯示紅點", () => {
    const html = render({ unseen: 0, open: false });
    expect(html).not.toContain("bg-destructive");
    expect(html).toContain('aria-label="新考卷通知"');
  });

  it("應該關著的時候不列考卷，不會自己跳出來", () => {
    const html = render({ unseen: 2, open: false });
    expect(html).not.toContain("C18T1");
    expect(html).not.toContain('role="dialog"');
  });

  it("應該點開後列出「你有 N 份新考卷」，點考卷名稱直接去考卷頁", () => {
    const html = render({ unseen: 0, open: true });
    expect(html).toContain("你有 2 份新考卷：");
    expect(html).toContain('href="/exam/s1"');
    expect(html).toContain('href="/exam/s2"');
    expect(html).toContain("C18T2");
  });

  it("應該在每份考卷標題上面標怎麼來的，跟著語言（#385、#388）", () => {
    const zhHtml = render({ unseen: 0, open: true });
    expect(zhHtml).toMatch(
      /<span aria-hidden="true">🎁<\/span><span>註冊送<\/span><\/span><span class="[^"]*\bblock\b[^"]*">C18T1</,
    );
    expect(zhHtml).toMatch(
      /<span aria-hidden="true">⭐<\/span><span>滿分送<\/span><\/span><span class="[^"]*\bblock\b[^"]*">C18T2</,
    );
    const enHtml = render({ unseen: 0, open: true }, "en");
    expect(enHtml).toContain(">Sign-up gift</span>");
    expect(enHtml).toContain(">Perfect score gift</span>");
  });

  it("應該在沒有新考卷時說目前沒有", () => {
    const html = render({ unseen: 0, open: true, exams: [] });
    expect(html).toContain("目前沒有新考卷");
  });

  it("應該讓手機上的鈴鐺和考卷連結至少 44px 高", () => {
    const html = render({ unseen: 1, open: true });
    expect(html).toMatch(/class="[^"]*\bh-11 w-11\b[^"]*"/);
    expect(html).toMatch(/<a [^>]*class="[^"]*\bmin-h-11\b/);
  });

  it("應該讓手機的面板對齊整條頂列、左右留邊，不跟著鈴鐺超出螢幕左邊", () => {
    // 手機鈴鐺右邊還有語言、選單：面板若靠右對齊鈴鐺、固定寬度，左半會跑出螢幕外
    const html = render({ unseen: 1, open: true });
    const panel =
      html.match(/<div role="dialog"[^>]*class="([^"]*)"/)?.[1].split(" ") ?? [];
    expect(panel).toEqual(
      expect.arrayContaining(["max-md:inset-x-3", "md:right-0", "md:w-72"]),
    );
    expect(panel).not.toContain("right-0");
    expect(panel).not.toContain("w-72");
    expect(panel).toEqual(expect.arrayContaining(["overflow-y-auto"]));
  });

  it("應該在英文介面用單複數", () => {
    expect(render({ unseen: 1, open: true, exams: [EXAMS[0]] }, "en")).toContain(
      "You have 1 new test:",
    );
    expect(render({ unseen: 2, open: true }, "en")).toContain("You have 2 new tests:");
  });
});

describe("NewExamsBell", () => {
  it("應該在沒有包 NewExamsProvider（不是學生）時什麼都不畫", () => {
    const html = renderToString(
      <NextIntlClientProvider locale="zh-TW" messages={zh} timeZone="UTC">
        <NewExamsBell />
      </NextIntlClientProvider>,
    );
    expect(html).toBe("");
  });
});
