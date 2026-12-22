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
  const { collect, use, google, services, browser, access, retention, changes } =
    p.sections;
  const isEn = locale === "en";
  /** 條文裡引用別條的寫法（寫死在翻譯檔），照段落的實際順序算 */
  const ref = (key: string) => {
    const keys = [...PRIVACY_SECTIONS.map((s) => s.key), "contact"];
    const no = keys.indexOf(key) + 1;
    return isEn ? `Section ${no}` : `第${"一二三四五六七八九"[no - 1]}條`;
  };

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
      .replaceAll("Marsen's Pro", "")
      // 境外處理、個資法那兩句的法律用語，不是資料所在地
      .replaceAll("the Republic of China (Taiwan)", "");
    expect(text).not.toMatch(
      /marsen|neon|cloudflare|\bR2\b|resend|cloud run|google (cloud|forms?|表單)|\baws\b|新加坡|[台臺]灣|singapore|taiwan/i,
    );
    expect(text).not.toMatch(
      /localStorage|資料庫|database|openid|token|雜湊|\bhash|guest_key|invite_code|google_login|-draft:|_URL/i,
    );
  });

  it("經營者應該寫個人開發者以 Marsen's Pro 名義經營", () => {
    expect(render(messages, locale)).toContain(
      isEn
        ? "ListenMore is operated by an individual developer under the name Marsen's Pro."
        : "多練／ListenMore 由個人開發者以 Marsen's Pro 名義經營。",
    );
  });

  it("開頭應該寫依本政策及法令處理、以英文版為準，不寫使用即視為同意", () => {
    const html = render(messages, locale);
    expect(p.intro).toContain(
      isEn
        ? "in accordance with this Policy and applicable laws"
        : "本網站依本政策及相關法令處理您之個人資料",
    );
    expect(p.intro).toContain(
      isEn ? "the English version shall prevail" : "如有歧異，以英文版為準",
    );
    expect(html).not.toMatch(
      /視為.{0,8}同意|deemed to|you (agree|consent)|constitutes? .*consent/i,
    );
  });

  it("保存期間應該以必要為限並寫明例外，瀏覽器的部分指到那一條，不寫天數和備份", () => {
    const { keep } = retention.items;
    for (const part of isEn
      ? [
          "only for the period necessary to provide the service",
          "required by law",
          "handling of disputes",
          "delete the personal data or cease to use it",
        ]
      : ["以提供服務所必要之期間為限", "依法令規定", "處理爭議", "予以刪除或停止利用"])
      expect(keep.text).toContain(part);
    expect(keep.text).toContain(ref("browser"));
    expect(keep.text).not.toMatch(/\d+ ?(日|天|個月|年|days?|months?|years?)/);
    expect(render(messages, locale)).not.toMatch(
      /備份|自動刪除|不設期限|沒有設定期限|一直(留著|保留)|永久|back(ed)?[ -]?up|deleted automatically|automatically deleted|indefinitely|are kept\./i,
    );
  });

  it("應該列出個資法第 3 條的五項權利", () => {
    for (const part of isEn
      ? [
          "Article 3 of the Personal Data Protection Act of the Republic of China (Taiwan)",
          "inquiry about or request to review",
          "request a copy",
          "supplemented or corrected",
          "collection, processing, or use cease",
          "request its deletion",
        ]
      : [
          "個人資料保護法第三條",
          "查詢或請求閱覽",
          "請求製給複製本",
          "請求補充或更正",
          "請求停止蒐集、處理或利用",
          "請求刪除",
        ])
      expect(retention.items.rights.text).toContain(part);
  });

  it("應該寫可以不提供資料，以及不提供 email、瀏覽器識別碼的影響", () => {
    for (const part of isEn
      ? [
          "freely choose",
          "unable to log in",
          "without logging in are not affected",
          "block or clear the browser identifier",
        ]
      : [
          "自由選擇是否提供",
          "將無法登入",
          "無須登入即可使用之功能不受影響",
          "封鎖或清除瀏覽器識別碼",
        ])
      expect(collect.items.voluntary.text).toContain(part);
  });

  it("應該承諾不出售、不提供給第三方作為自身用途，並寫明必要時只委託列出的服務", () => {
    const [sell, own] = isEn
      ? [
          "does not sell",
          "does not provide it to third parties for their own marketing or other purposes",
        ]
      : ["不出售", "不提供予第三方作為其自身之行銷或其他用途"];
    for (const { text } of [use.items.never, google.items.share]) {
      expect(text).toContain(sell);
      expect(text).toContain(own);
      expect(text).toContain(ref("services"));
    }
    expect(render(messages, locale)).not.toMatch(/轉讓|\btransfer (your|it)\b/i);
  });

  it("AI 服務應該只收到老師的審稿判定、意見、日期，不收到 email", () => {
    expect(services.items.ai.text).toContain(
      isEn
        ? "only teachers' review decisions, comments, and dates; the Site does not provide it with account email addresses"
        : "僅取得老師之審稿判定、意見及日期；本網站不提供帳號之電子郵件地址",
    );
    expect(google.items.share.text).not.toMatch(/\bAI\b/);
    expect(use.items.operate.text).toContain(
      isEn
        ? "provide teachers' review decisions, comments, and dates to an AI service"
        : "將老師之審稿判定、意見及日期提供予 AI 服務",
    );
  });

  it("錯誤紀錄應該寫只存放於網站主機，資料可能在境外處理", () => {
    expect(collect.items.connection.text).toContain(
      isEn
        ? "stored only with the web hosting service"
        : "僅存放於第四條所載之網站主機服務",
    );
    expect(collect.items.connection.text).toContain(ref("services"));
    expect(services.items.hosting.text).toContain(isEn ? "error logs" : "錯誤紀錄");
    expect(services.lead).toContain(
      isEn
        ? "may be processed outside the Republic of China (Taiwan)"
        : "可能於中華民國境外處理",
    );
  });

  it("聯絡方式應該是 mailto 連結，寫出 email，是頁面唯一的連結", () => {
    const html = render(messages, locale);
    expect(PRIVACY_CONTACT_EMAIL).toBe("admin@marsen.me");
    expect(html).toMatch(/<a href="mailto:admin@marsen\.me"[^>]*>admin@marsen\.me<\/a>/);
    expect(html.match(/<a /g)).toHaveLength(1);
  });

  it("行使權利應該寫寄信、從登入用的 email 寄出或寫明，人工確認本人後才辦理", () => {
    const { how, where } = retention.items;
    const [confirm, from, include] = isEn
      ? [
          "after confirming that the request is made by you",
          "from the email address you use to log in",
          "stating that address",
        ]
      : ["確認係您本人後辦理", "以您登入所用之電子郵件地址寄出", "於信中載明該地址"];
    expect(how.text).toContain(confirm);
    expect(where.text).toContain(ref("contact"));
    expect(where.text).toContain(from);
    expect(where.text).toContain(include);
    expect(google.items.delete.text).toContain(ref("retention"));
    expect(google.items.use.text).toContain(ref("use"));
  });

  it("管理員看得到取得方式和日期，應該寫可能推知曾滿分，不保證看不到成績", () => {
    for (const part of isEn
      ? [
          "including how and when they were acquired",
          "answers or scores",
          "infer from the manner of acquisition",
        ]
      : ["取得方式與取得日期", "不得查閱個人之答案及分數", "知悉您曾獲滿分"])
      expect(access.items.admin.text).toContain(part);
  });

  it("利用目的應該以第二條所列為準，不寫成只限網站功能", () => {
    expect(use.items.never.text).toContain(
      isEn
        ? "for any purpose other than those set out in this Section"
        : "不於本條所列目的以外利用之",
    );
    expect(google.items.share.text).toContain(ref("use"));
    for (const { text } of [use.items.never, google.items.share])
      expect(text).not.toMatch(/本網站功能|features of the Site/);
  });

  it("應該寫利用之期間、地區、對象及方式，條號指到對的條", () => {
    const { text } = use.items.scope;
    for (const part of isEn
      ? ["Period:", "Territory:", "Recipients:", "Manner:"]
      : ["期間", "地區", "對象", "方式"])
      expect(text).toContain(part);
    for (const key of ["retention", "services", "access"])
      expect(text).toContain(ref(key));
  });

  it("應該寫安全維護、未成年人、法定期限，以及刪除範圍含意見回饋和來信", () => {
    const parts: [string, string][] = isEn
      ? [
          [access.items.security.text, "encrypted connections"],
          [collect.items.minors.text, "consent of your legal representative"],
          [retention.items.how.text, "time limits prescribed by law"],
          [retention.items.scope.text, "your feedback and correspondence"],
          [browser.items.googleLogin.text, "the page to return to after login"],
        ]
      : [
          [access.items.security.text, "以加密連線傳輸"],
          [collect.items.minors.text, "法定代理人同意"],
          [retention.items.how.text, "依法定期限處理"],
          [retention.items.scope.text, "意見回饋及來信得一併請求刪除"],
          [browser.items.googleLogin.text, "登入後應返回之頁面"],
        ];
    for (const [text, part] of parts) expect(text).toContain(part);
  });

  it("政策變更應該在本頁公告；變更 Google 資料的用法要先通知並取得同意", () => {
    expect(changes.items.notice.text).toContain(isEn ? "on this page" : "於本頁公告");
    expect(changes.items.google.text).toContain(ref("google"));
    expect(changes.items.google.text).toContain(
      isEn ? "notify you and obtain your consent" : "通知您，並取得您之同意",
    );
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
