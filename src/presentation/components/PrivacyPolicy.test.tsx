import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../messages/en.json";
import zh from "../../../messages/zh-TW.json";
import { PRIVACY_BROWSER_ITEMS, PRIVACY_UPDATED } from "@/presentation/content/privacy";
import { PrivacyPolicy } from "./PrivacyPolicy";

const FORM = "https://forms.example/x";
const LOCALES = [
  ["zh-TW", zh],
  ["en", en],
] as const;

function render(messages: typeof zh, locale: string, contactHref?: string) {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={messages}
      timeZone="UTC"
      onError={(e) => {
        throw e;
      }}
    >
      <PrivacyPolicy contactHref={contactHref} />
    </NextIntlClientProvider>,
  )
    .replaceAll("&#x27;", "'")
    .replaceAll("&quot;", '"');
}

describe.each(LOCALES)("隱私權政策（%s）", (locale, messages) => {
  const p = messages.privacy;
  const { retention, collect, services, contact } = p.sections;

  it("應該有標題、最後更新日和每一段的標題，沒有漏翻的 key", () => {
    const html = render(messages, locale, FORM);
    expect(html).toContain(p.title);
    expect(html).toContain(PRIVACY_UPDATED);
    for (const s of Object.values(p.sections)) expect(html).toContain(s.title);
    expect(html).not.toContain("privacy.sections");
  });

  it("翻譯檔的每個項目都應該出現在頁面上（有表單、沒表單合起來）", () => {
    const html = render(messages, locale, FORM) + render(messages, locale);
    for (const s of Object.values(p.sections)) {
      if (!("items" in s)) continue;
      for (const item of Object.values(s.items))
        expect(html).toContain(typeof item === "string" ? item : item.text);
    }
  });

  it("應該列出全部 cookie 和瀏覽器暫存的名稱", () => {
    const html = render(messages, locale);
    for (const { name } of PRIVACY_BROWSER_ITEMS)
      expect(html).toContain(`<code>${name}</code>`);
  });

  it("有表單網址：聯絡方式連到表單、開新分頁，刪除寫用表單申請", () => {
    const html = render(messages, locale, FORM);
    expect(html).toMatch(new RegExp(`<a href="${FORM}" target="_blank"`));
    expect(html).toContain(retention.items.howForm.text);
    expect(html).not.toContain(retention.items.howNone.text);
    expect(html).not.toContain(contact.none);
  });

  it("沒有表單網址：寫明還沒開放，沒有連結，也不提表單", () => {
    const html = render(messages, locale);
    expect(html).toContain(contact.none);
    expect(html).toContain(retention.items.howNone.text);
    expect(html).not.toContain("<a ");
    expect(html).not.toContain(retention.items.howForm.text);
    expect(html).not.toContain(collect.items.feedback.text);
    expect(html).not.toContain(services.items.googleForms.text);
  });
});

/** 程式裡寫死的 cookie 名稱和 localStorage 前綴 */
function namesInCode(dir = "src"): string[] {
  return readdirSync(dir, { recursive: true, encoding: "utf8" })
    .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
    .flatMap((f) => {
      const src = readFileSync(join(dir, f), "utf8");
      return [
        ...src.matchAll(/const [A-Z_]*COOKIE = "([^"]+)"/g),
        ...src.matchAll(/const PREFIX = "([^"]+-draft:)"/g),
        ...src.matchAll(/`(google_login_)\$\{/g),
      ].map((m) => m[1]);
    });
}

describe("隱私權政策的 cookie 清單", () => {
  it("應該跟程式裡的 cookie、瀏覽器暫存一致（新增時要補進政策）", () => {
    const listed = PRIVACY_BROWSER_ITEMS.map((i) => i.name.replace("…", ""));
    expect(namesInCode().sort()).toEqual([...listed].sort());
  });
});
