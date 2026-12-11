import { describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { useTranslations } from "next-intl";
import { EXAM_LOCALE } from "@/domain/i18n/locale";
import { FixedLocale, LocaleProvider } from "./LocaleProvider";
import { LocaleAnchor, LocaleLink } from "./LocaleLink";

const nav = vi.hoisted(() => ({ pathname: "/zh-TW/exam" as string | null }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.pathname }));

const messages = {
  "zh-TW": { exam: { start: "開始考試" } },
  en: { exam: { start: "START" } },
};

function StartLabel() {
  const t = useTranslations("exam");
  return <b>{t("start")}</b>;
}

const render = (pathname: string | null, node: React.ReactNode) => {
  nav.pathname = pathname;
  return renderToString(
    <LocaleProvider initialLocale="en" messages={messages} timeZone="Asia/Taipei">
      {node}
    </LocaleProvider>,
  );
};

describe("LocaleProvider 的語言看網址（#360）", () => {
  it("應該用網址上的語言，不用伺服器給的 initialLocale", () => {
    expect(render("/zh-TW/exam", <StartLabel />)).toContain("<b>開始考試</b>");
    expect(render("/en/exam", <StartLabel />)).toContain("<b>START</b>");
  });

  it("網址沒有語言時應該用 initialLocale", () => {
    expect(render("/nope.txt", <StartLabel />)).toContain("<b>START</b>");
  });
});

describe("LocaleLink、LocaleAnchor", () => {
  it("應該把站內路徑加上網址上的語言", () => {
    const html = render(
      "/zh-TW/exam",
      <>
        <LocaleLink href="/exam/history?page=2">a</LocaleLink>
        <LocaleAnchor href="/login">b</LocaleAnchor>
      </>,
    );
    expect(html).toContain('href="/zh-TW/exam/history?page=2"');
    expect(html).toContain('href="/zh-TW/login"');
  });

  it("# 和外部網址應該不動", () => {
    const html = render(
      "/en",
      <>
        <LocaleAnchor href="#demo">a</LocaleAnchor>
        <LocaleAnchor href="mailto:a@b.c">b</LocaleAnchor>
      </>,
    );
    expect(html).toContain('href="#demo"');
    expect(html).toContain('href="mailto:a@b.c"');
  });

  it("考試介面固定英文時，連結還是留在網址的語言", () => {
    const html = render(
      "/zh-TW/exam/s1",
      <FixedLocale locale={EXAM_LOCALE}>
        <StartLabel />
        <LocaleAnchor href="/exam">back</LocaleAnchor>
      </FixedLocale>,
    );
    expect(html).toContain("<b>START</b>");
    expect(html).toContain('href="/zh-TW/exam"');
  });

  it("沒有 LocaleProvider 時應該原樣（proxy 會補語言）", () => {
    expect(renderToString(<LocaleAnchor href="/exam">a</LocaleAnchor>)).toContain(
      'href="/exam"',
    );
  });
});
