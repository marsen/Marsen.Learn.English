import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../messages/en.json";
import zh from "../../../messages/zh-TW.json";
import { PRIVACY_SECTIONS, PRIVACY_UPDATED } from "@/presentation/content/privacy";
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
      for (const item of Object.values(s.items)) {
        expect(html).toContain(item.label);
        expect(html).toContain(item.text);
      }
    }
  });

  it("不應該出現個人姓名、服務商名稱、資料所在地、cookie 名稱和技術用語", () => {
    const text = JSON.stringify(p) + render(messages, locale, FORM);
    expect(text).not.toMatch(
      /marsen|neon|cloudflare|\bR2\b|resend|cloud run|google (cloud|forms?|表單)|aws|新加坡|[台臺]灣|singapore|taiwan/i,
    );
    expect(text).not.toMatch(
      /localStorage|資料庫|database|openid|token|雜湊|\bhash|guest_key|invite_code|google_login|-draft:|_URL/i,
    );
  });

  it("應該寫經營者是網站名稱", () => {
    expect(render(messages, locale)).toContain(
      contact.operator.replace("{brand}", messages.common.brand),
    );
  });

  it("應該承諾不出售、不轉讓、不用在網站功能以外，並寫明只交給列出的服務處理", () => {
    const [promise, google] =
      locale === "en"
        ? [
            "We will not sell or transfer your data, or use it for anything other than the site's features.",
            "We will not sell or transfer it",
          ]
        : [
            "我們不會出售、轉讓你的資料，也不會把資料用在網站功能以外的用途。",
            "不會出售、轉讓",
          ];
    expect(p.sections.use.items.never.text).toContain(promise);
    expect(p.sections.google.items.share.text).toContain(google);
    for (const { text } of [p.sections.use.items.never, p.sections.google.items.share])
      expect(text).toContain(services.title);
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
    expect(html).not.toContain(services.items.form.text);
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

/** 程式裡的名稱 → 政策的項目（頁面只寫用途，不寫名稱） */
const BROWSER_ITEM_BY_NAME = {
  session: "session",
  guest_key: "guestKey",
  invite_code: "inviteCode",
  google_login_: "googleLogin",
  locale: "locale",
  tz: "tz",
  "exam-draft:": "examDraft",
  "review-draft:": "reviewDraft",
};

describe("隱私權政策的 cookie 清單", () => {
  it("應該跟程式裡的 cookie、瀏覽器暫存一致（新增時要補進政策）", () => {
    expect(namesInCode().sort()).toEqual(Object.keys(BROWSER_ITEM_BY_NAME).sort());
    const listed = PRIVACY_SECTIONS.find((s) => s.key === "browser")?.items;
    expect(listed?.map((i) => i.key)).toEqual(Object.values(BROWSER_ITEM_BY_NAME));
  });
});
