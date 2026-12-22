import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import en from "../../../messages/en.json";
import zh from "../../../messages/zh-TW.json";
import {
  PRIVACY_CONTACT_EMAIL,
  PRIVACY_SECTIONS,
  PRIVACY_UPDATED,
} from "@/presentation/content/privacy";
import { PrivacyPolicy } from "./PrivacyPolicy";

const LOCALES = [
  ["zh-TW", zh],
  ["en", en],
] as const;

function render(messages: typeof zh, locale: string) {
  return renderToString(
    <NextIntlClientProvider
      locale={locale}
      messages={messages}
      timeZone="UTC"
      onError={(e) => {
        throw e;
      }}
    >
      <PrivacyPolicy />
    </NextIntlClientProvider>,
  )
    .replaceAll("&#x27;", "'")
    .replaceAll("&quot;", '"');
}

describe.each(LOCALES)("隱私權政策（%s）", (locale, messages) => {
  const p = messages.privacy;
  const { retention, services, contact } = p.sections;

  it("應該有標題、最後更新日和每一段的標題，沒有漏翻的 key", () => {
    const html = render(messages, locale);
    expect(html).toContain(p.title);
    expect(html).toContain(PRIVACY_UPDATED);
    for (const s of Object.values(p.sections)) expect(html).toContain(s.title);
    expect(html).not.toContain("privacy.sections");
  });

  it("翻譯檔的每個項目都應該出現在頁面上", () => {
    const html = render(messages, locale);
    for (const s of Object.values(p.sections)) {
      if (!("items" in s)) continue;
      for (const item of Object.values(s.items)) {
        expect(html).toContain(item.label);
        expect(html).toContain(item.text);
      }
    }
  });

  it("除了聯絡 email 和品牌 Marsen's Pro，不應該出現個人姓名、服務商名稱、資料所在地、cookie 名稱和技術用語", () => {
    const text = (JSON.stringify(p) + render(messages, locale))
      .replaceAll(PRIVACY_CONTACT_EMAIL, "")
      .replaceAll("Marsen's Pro", "");
    expect(text).not.toMatch(
      /marsen|neon|cloudflare|\bR2\b|resend|cloud run|google (cloud|forms?|表單)|aws|新加坡|[台臺]灣|singapore|taiwan/i,
    );
    expect(text).not.toMatch(
      /localStorage|資料庫|database|openid|token|雜湊|\bhash|guest_key|invite_code|google_login|-draft:|_URL/i,
    );
  });

  it("應該寫網站是 Marsen's Pro 的產品", () => {
    expect(render(messages, locale)).toContain(
      locale === "en"
        ? "ListenMore is a product of Marsen's Pro."
        : "多練／ListenMore 是 Marsen's Pro 的產品。",
    );
  });

  it("保存期限應該只寫需要的期間和隨時可以申請刪除，不寫期限細節和備份", () => {
    expect(retention.items.keep.text).toBe(
      locale === "en"
        ? "We keep data only for as long as it is needed to provide the site's features. You can email us at any time to ask for it to be deleted."
        : "我們只在提供網站功能需要的期間保存資料；你可以隨時寄信申請刪除。",
    );
    expect(render(messages, locale)).not.toMatch(
      /備份|自動刪除|不設期限|沒有設定期限|一直(留著|保留)|永久|back(ed)?[ -]?up|deleted automatically|automatically deleted|indefinitely|are kept\./i,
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

  it("聯絡方式應該是 mailto 連結，寫出 email，是頁面唯一的連結", () => {
    const html = render(messages, locale);
    expect(PRIVACY_CONTACT_EMAIL).toBe("admin@marsen.me");
    expect(html).toMatch(/<a href="mailto:admin@marsen\.me"[^>]*>admin@marsen\.me<\/a>/);
    expect(html.match(/<a /g)).toHaveLength(1);
  });

  it("申請刪除應該寫寄信、從登入用的 email 寄出或寫明，人工確認本人後才刪", () => {
    const { how, where } = retention.items;
    const [confirm, from, include] =
      locale === "en"
        ? [
            "after confirming it is you",
            "from the email you log in with",
            "include that email",
          ]
        : ["確認是你本人後刪除", "從你登入用的 email 寄出", "寫明登入用的 email"];
    expect(how.text).toContain(confirm);
    expect(where.text).toContain(contact.title);
    expect(where.text).toContain(from);
    expect(where.text).toContain(include);
  });

  it("不應該再提聯絡表單", () => {
    expect(render(messages, locale)).not.toMatch(/聯絡表單|contact form/i);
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
