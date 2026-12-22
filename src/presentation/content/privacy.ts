/**
 * 隱私權政策（#392）的結構：段落和項目的順序、最後更新日。文字在翻譯檔 privacy.*。
 * 內容照程式實際行為寫。新增或改動收集的資料、cookie、瀏覽器暫存、外部服務時，
 * 這裡和翻譯檔要一起改，並更新 PRIVACY_UPDATED（漏列 cookie、暫存時 PrivacyPolicy.test.tsx 會失敗）。
 * 頁面不寫個人姓名、服務商名稱、資料所在地、cookie 名稱和內部機制，用一般說法（測試會擋）。
 */
export const PRIVACY_UPDATED = "2026-12-23";

type Item = {
  key: string;
  /** 只在有（form）／沒有（noForm）聯絡表單時才顯示；沒寫＝都顯示 */
  only?: "form" | "noForm";
};
type Section = { key: string; lead?: true; note?: true; items: readonly Item[] };

/** 對應 privacy.sections.<key>.title／lead／note／items.<key>.label／text（最後的聯絡方式另外排） */
export const PRIVACY_SECTIONS: readonly Section[] = [
  {
    key: "collect",
    items: [
      { key: "email" },
      { key: "loginCode" },
      { key: "attempts" },
      { key: "account" },
      { key: "invite" },
      { key: "staff" },
      { key: "feedback", only: "form" },
      { key: "connection" },
    ],
  },
  {
    key: "use",
    items: [
      { key: "login" },
      { key: "exam" },
      { key: "protect" },
      { key: "operate" },
      { key: "never" },
    ],
  },
  {
    key: "google",
    items: [
      { key: "access" },
      { key: "use" },
      { key: "store" },
      { key: "share" },
      { key: "delete" },
    ],
  },
  {
    key: "services",
    lead: true,
    items: [
      { key: "hosting" },
      { key: "storage" },
      { key: "mail" },
      { key: "googleLogin" },
      { key: "audio" },
      { key: "ai" },
      { key: "form", only: "form" },
    ],
  },
  {
    key: "browser",
    lead: true,
    note: true,
    items: [
      { key: "session" },
      { key: "guestKey" },
      { key: "inviteCode" },
      { key: "googleLogin" },
      { key: "locale" },
      { key: "tz" },
      { key: "examDraft" },
      { key: "reviewDraft" },
    ],
  },
  {
    key: "access",
    items: [
      { key: "operator" },
      { key: "admin" },
      { key: "teacher" },
      { key: "inviter" },
      { key: "others" },
    ],
  },
  {
    key: "retention",
    items: [
      { key: "keep" },
      { key: "how" },
      { key: "howForm", only: "form" },
      { key: "howNone", only: "noForm" },
      { key: "scope" },
      { key: "guest" },
      { key: "providers" },
    ],
  },
];
