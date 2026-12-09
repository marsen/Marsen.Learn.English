import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { useTranslations } from "next-intl";
import { EXAM_LOCALE } from "@/domain/i18n/locale";
import { FixedLocale, LocaleProvider } from "./LocaleProvider";

const messages = {
  "zh-TW": { exam: { start: "開始考試" } },
  en: { exam: { start: "START" } },
};

function StartLabel() {
  const t = useTranslations("exam");
  return <b>{t("start")}</b>;
}

describe("FixedLocale", () => {
  it("應該在介面是中文時，包在裡面的文字固定用英文，外面照常中文", () => {
    const html = renderToString(
      <LocaleProvider initialLocale="zh-TW" messages={messages} timeZone="Asia/Taipei">
        <StartLabel />
        <FixedLocale locale={EXAM_LOCALE}>
          <StartLabel />
        </FixedLocale>
      </LocaleProvider>,
    );
    expect(html).toContain("<b>開始考試</b>");
    expect(html).toContain('<div lang="en" class="contents"><b>START</b></div>');
  });

  it("應該在沒有 LocaleProvider 時直接報錯（拿不到翻譯檔）", () => {
    expect(() =>
      renderToString(
        <FixedLocale locale="en">
          <StartLabel />
        </FixedLocale>,
      ),
    ).toThrow("LocaleProvider");
  });
});
