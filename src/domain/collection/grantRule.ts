import type { Role } from "@/domain/account/role";
import type { GrantSource, HoldingSource } from "./holding";
import { weekKeyOf, weekStartOf } from "./week";

/**
 * 發放規則（#370）：觸發事件＋條件＋給什麼＋限制。
 * - 觸發事件：on＋GrantEvent（看考卷 visit、交卷 handIn）
 * - 條件：plan 回不回 null，加上 unlessHolds
 * - 給什麼：count 份、pick 怎麼挑（目前只有從可解鎖池隨機挑）
 * - 限制：eventKey 決定頻率（一輩子一次＝固定鍵、每週一次＝週的鍵），冪等靠資料庫的唯一索引
 * 規則只算出「要做什麼」（GrantPlan），真正寫入在 HoldingRepository.grantRandom（一句 SQL）。
 */

/** 觸發事件：會員看自己的考卷（考卷清單、學生總覽） */
export type VisitEvent = {
  type: "visit";
  accountId: string;
  roles: readonly Role[];
  accountCreatedAt: Date;
  /** 透過別人的邀請連結註冊的（#354） */
  invited: boolean;
  /** 透過自己的邀請連結註冊的朋友數（#354） */
  invitedFriends: number;
  at: Date;
};

/**
 * 觸發事件：交卷（#381）。只在交卷那一刻發生一次（SubmitExam 寫入成功之後，見 rewardFirstPerfect.ts），
 * 之後不再補判；逾時結算、補結算一律白卷，不會全對。
 */
export type HandInEvent = {
  type: "handIn";
  accountId: string;
  roles: readonly Role[];
  setId: string;
  /** 這筆作答的交卷時間 */
  at: Date;
  /** 完整考卷全對（domain/examSet/fullExam.ts 的 isPerfectFullExam） */
  perfectFullExam: boolean;
  /** 這筆是這個帳號對這份考卷最早交的一筆 */
  firstHandIn: boolean;
};

export type GrantEvent = VisitEvent | HandInEvent;

/** 規則用到的可調參數（application 從環境變數注入；domain 不讀環境變數） */
export type GrantConfig = {
  /** 註冊送幾份（SIGNUP_GRANT_COUNT） */
  signupCount: number;
  /** 邀請朋友累計最多拿幾份（INVITE_GRANT_MAX） */
  inviteMax: number;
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
    if (event.type !== "visit" || !isStudent(event.roles)) return null;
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
    if (event.type !== "visit" || !isStudent(event.roles)) return null;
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

/**
 * 滿分送（#381）：學生第一次交某份完整考卷就全對，從可解鎖池隨機送 1 份。
 * 鍵是那份考卷，一輩子一次；之後重考全對不送（不是第一次）。
 * 拿到的時間記那筆作答的交卷時間，成績頁靠它判斷「這次」有送（PerfectGrantNotice，application/collection/perfectGrantNotice.ts）。
 */
export const perfectRule: GrantRule = {
  id: "perfect",
  on: "handIn",
  plan(event) {
    if (event.type !== "handIn" || !isStudent(event.roles)) return null;
    if (!event.perfectFullExam || !event.firstHandIn) return null;
    return {
      accountId: event.accountId,
      source: "perfect",
      eventKey: perfectEventKey(event.setId),
      count: 1,
      pick: "random",
      acquiredAt: event.at,
      unlessHolds: [],
    };
  },
};

/**
 * 滿分送的冪等鍵前段：每份考卷一個。
 * source_ref＝eventKey＋`#`＋k，跟 HoldingRepository.grantRandom 的 SQL（`eventKey || '#' || k`）一致；
 * 這個格式重複在兩處（另一處是 PerfectGrantNotice 查 `${perfectEventKey(setId)}#1`），改格式兩邊要一起改。
 */
export const perfectEventKey = (setId: string) => `set:${setId}`;

/**
 * 受邀註冊送（#354）：透過邀請連結註冊的學生，看考卷時從可解鎖池隨機送 1 份（註冊送另計）。
 * 鍵固定，一輩子一次；池子空時之後補。
 */
export const invitedRule: GrantRule = {
  id: "invited",
  on: "visit",
  plan(event) {
    if (event.type !== "visit" || !isStudent(event.roles) || !event.invited) return null;
    return {
      accountId: event.accountId,
      source: "invited",
      eventKey: "invited",
      count: 1,
      pick: "random",
      acquiredAt: event.at,
      unlessHolds: [],
    };
  },
};

/**
 * 邀請朋友送（#354）：每有一位朋友透過連結註冊，邀請人看考卷時從可解鎖池隨機送 1 份，累計最多 inviteMax 份。
 * 鍵固定、補到 min(朋友數, 上限) 份：上限調大後補到新的份數；沒有學生角色的期間不送，恢復後補。
 */
export const inviteRule: GrantRule = {
  id: "invite",
  on: "visit",
  plan(event, config) {
    if (event.type !== "visit" || !isStudent(event.roles)) return null;
    const count = Math.min(event.invitedFriends, config.inviteMax);
    if (count === 0) return null;
    return {
      accountId: event.accountId,
      source: "invite",
      eventKey: "invite",
      count,
      pick: "random",
      acquiredAt: event.at,
      unlessHolds: [],
    };
  },
};

/** 全部的規則，照這個順序跑（註冊送先） */
export const GRANT_RULES: readonly GrantRule[] = [
  signupRule,
  weeklyRule,
  perfectRule,
  invitedRule,
  inviteRule,
];

/** 這個事件要做的發放（照規則順序；條件不成立的不列） */
export function plansFor(event: GrantEvent, config: GrantConfig): GrantPlan[] {
  return GRANT_RULES.filter((r) => r.on === event.type).flatMap((r) => {
    const plan = r.plan(event, config);
    return plan ? [plan] : [];
  });
}
