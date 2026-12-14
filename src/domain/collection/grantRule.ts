import type { Role } from "@/domain/account/role";
import type { GrantSource, HoldingSource } from "./holding";
import { weekKeyOf, weekStartOf } from "./week";

/**
 * 發放規則（#370）：觸發事件＋條件＋給什麼＋限制。
 * - 觸發事件：on＋GrantEvent
 * - 條件：plan 回不回 null，加上 unlessHolds
 * - 給什麼：count 份、pick 怎麼挑（目前只有從可解鎖池隨機挑）
 * - 限制：eventKey 決定頻率（一輩子一次＝固定鍵、每週一次＝週的鍵），冪等靠資料庫的唯一索引
 * 規則只算出「要做什麼」（GrantPlan），真正寫入在 HoldingRepository.grantRandom（一句 SQL）。
 */

/** 觸發事件：會員看自己的考卷（考卷清單、學生總覽） */
export type GrantEvent = {
  type: "visit";
  accountId: string;
  roles: readonly Role[];
  accountCreatedAt: Date;
  at: Date;
};

/** 規則用到的可調參數（application 從環境變數注入；domain 不讀環境變數） */
export type GrantConfig = {
  /** 註冊送幾份（SIGNUP_GRANT_COUNT） */
  signupCount: number;
};

/** 一次發放要做什麼 */
export type GrantPlan = {
  accountId: string;
  /** 規則 id，寫進擁有的 source */
  source: GrantSource;
  /** 冪等鍵前段；每一份的 source_ref＝`${eventKey}#${k}`，k＝1..count */
  eventKey: string;
  /** 補到這個份數：同一個 eventKey 已經給過的 k 不重給 */
  count: number;
  /** 怎麼挑：從可解鎖池隨機挑（之後可加自選） */
  pick: "random";
  acquiredAt: Date;
  /** 帳號有這些來源的擁有（含已放掉的）就整批不給 */
  unlessHolds: HoldingSource[];
};

export type GrantRule = {
  id: GrantSource;
  on: GrantEvent["type"];
  /** 條件不成立回 null */
  plan(event: GrantEvent, config: GrantConfig): GrantPlan | null;
};

const isStudent = (roles: readonly Role[]) => roles.includes("student");

/**
 * 註冊送：學生第一次看考卷時，從可解鎖池隨機送 N 份。
 * 鍵固定，一輩子一次；池子不夠時之後補到 N 份。
 * 擁有表之前就有的會員（有 legacy）已經保留全部，不送。
 */
export const signupRule: GrantRule = {
  id: "signup",
  on: "visit",
  plan(event, config) {
    if (!isStudent(event.roles)) return null;
    return {
      accountId: event.accountId,
      source: "signup",
      eventKey: "signup",
      count: config.signupCount,
      pick: "random",
      acquiredAt: event.at,
      unlessHolds: ["legacy"],
    };
  },
};

/**
 * 每週送（2026-12-15 定案 2、7）：學生這週第一次看考卷時，從可解鎖池隨機送 1 份。
 * 鍵是這週（台灣時間星期一），沒來的週不累積；池子空了不寫，鍵沒用掉，同一週有新考卷上架再來看就拿到。
 * 註冊那週已經拿了註冊送的，不另送：帳號要在這週開始之前就建立。
 */
export const weeklyRule: GrantRule = {
  id: "weekly",
  on: "visit",
  plan(event) {
    if (!isStudent(event.roles)) return null;
    if (event.accountCreatedAt.getTime() >= weekStartOf(event.at).getTime()) return null;
    return {
      accountId: event.accountId,
      source: "weekly",
      eventKey: `week:${weekKeyOf(event.at)}`,
      count: 1,
      pick: "random",
      acquiredAt: event.at,
      unlessHolds: [],
    };
  },
};

/** 全部的規則，照這個順序跑（註冊送先） */
export const GRANT_RULES: readonly GrantRule[] = [signupRule, weeklyRule];

/** 這個事件要做的發放（照規則順序；條件不成立的不列） */
export function plansFor(event: GrantEvent, config: GrantConfig): GrantPlan[] {
  return GRANT_RULES.filter((r) => r.on === event.type).flatMap((r) => {
    const plan = r.plan(event, config);
    return plan ? [plan] : [];
  });
}
