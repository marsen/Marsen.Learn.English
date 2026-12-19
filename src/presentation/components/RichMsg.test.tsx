import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../messages/zh-TW.json";
import { RichMsg } from "./RichMsg";

function render(id: string) {
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <RichMsg id={id} />
    </NextIntlClientProvider>,
  );
}

const classesOf = (html: string, href: string) =>
  html.match(new RegExp(`<a href="${href}" class="([^"]*)"`))?.[1].split(" ") ?? [];

describe("RichMsg 連結", () => {
  it("應該讓登入連結在手機至少 44px 高，左右點擊區加寬但字不移位", () => {
    const cls = classesOf(render("examList.guestHint"), "/login");
    expect(cls).toEqual(
      expect.arrayContaining([
        "max-md:inline-flex",
        "max-md:min-h-11",
        "max-md:items-center",
        "max-md:px-2",
        "max-md:-mx-2",
      ]),
    );
  });

  it("應該讓登入連結在電腦維持原本的樣子（只加 max-md: 的 class）", () => {
    const cls = classesOf(render("examList.guestHint"), "/login");
    expect(cls.filter((c) => !c.startsWith("max-md:"))).toEqual([
      "text-primary",
      "underline",
    ]);
  });

  it("應該不動題組清單連結", () => {
    const cls = classesOf(render("dashboard.noTrialWarning"), "/admin/sets");
    expect(cls).toEqual(["underline"]);
  });

  it("應該讓滿分送的提示連到考卷清單，手機點擊區跟登入連結一樣（#381）", () => {
    const html = render("result.perfectGrant");
    expect(html).toContain("你得到一份新考卷");
    expect(classesOf(html, "/exam")).toEqual(
      classesOf(render("examList.guestHint"), "/login"),
    );
  });
});
