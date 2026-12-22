/**
 * 擁有（#354、#368）：某帳號在一段時間內擁有某題組（整份或其中一段）。
 * 一筆＝一段擁有期間；放掉只記放掉的時間，不刪資料（名鑑、統計、交換歷史靠它）。
 * 同一個帳號、題組、範圍同時只能有一筆有效（還沒放掉）的。
 */

/** 擁有的範圍：整份，或完整考卷的某一段（碎片、局部考用；#368 只寫整份） */
export type HoldingScope = "full" | "s1" | "s2" | "s3" | "s4";

/**
 * 從哪裡來（值的順序就是畫面列出的順序）：
 * - legacy：擁有表之前、或「要擁有才能考」之前，會員考得到、開考就算擁有
 * - trial：路人考過、登入後作答認領到帳號下
 * - signup、weekly：發放規則（#370，見 grantRule.ts），值就是規則 id
 * - perfect：第一次交完整考卷全對送 1 份（#381，見 grantRule.ts）
 * - invited、invite：透過邀請連結註冊送 1 份；朋友註冊，邀請人拿 1 份（#354，見 grantRule.ts）
 * 之後一條發放規則加一個；每個值都要有翻譯 examSet.holdingSource.<值>（#385），
 * 和標籤的 emoji、顏色（presentation/components/exam/HoldingSourceLabel.tsx 的 SOURCE_STYLE，#388）。
 */
export const HOLDING_SOURCES = [
  "signup",
  "weekly",
  "perfect",
  "invited",
  "invite",
  "trial",
  "legacy",
] as const;

export type HoldingSource = (typeof HOLDING_SOURCES)[number];

/** 資料庫的 source 是 text，讀出來可能是這版程式不認得的值（例如退版之後） */
export function isHoldingSource(value: string): value is HoldingSource {
  return (HOLDING_SOURCES as readonly string[]).includes(value);
}

/** 發放規則來的所有來源（legacy、trial 不是規則）；新考卷通知只看這些 */
export const GRANT_SOURCES = [
  "signup",
  "weekly",
  "perfect",
  "invited",
  "invite",
] as const satisfies readonly HoldingSource[];

export type GrantSource = (typeof GRANT_SOURCES)[number];

/** 要寫入的一筆擁有 */
export type NewHolding = {
  accountId: string;
  setId: string;
  scope: HoldingScope;
  source: HoldingSource;
  /** 這次發放的冪等鍵（事件鍵＋第幾份）；legacy、trial 沒有 */
  sourceRef: string | null;
  acquiredAt: Date;
  /** 可用次數；null＝不限 */
  maxUses: number | null;
};
