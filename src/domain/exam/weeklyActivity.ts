import type { Account } from "@/domain/account/account";
import type { Attempt } from "./attempt";

/** 統計的期間：從現在往回 7×24 小時（不看日曆天，所以不用管時區） */
export const ACTIVITY_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;

/** 統計期間的起點 */
export function activitySince(now: Date): Date {
  return new Date(now.getTime() - ACTIVITY_WINDOW_MS);
}

/** 作答的主人 */
export type AttemptOwner = Pick<Attempt, "accountId" | "guestId">;

/**
 * 誰的作答：有帳號看帳號，沒帳號看路人的瀏覽器識別。
 * 兩個都沒有（帳號被刪掉的舊作答）就是 null，不算人。
 */
export function ownerKey(owner: AttemptOwner): string | null {
  if (owner.accountId !== null) return `a:${owner.accountId}`;
  if (owner.guestId !== null) return `g:${owner.guestId}`;
  return null;
}

/** 管理員或老師：統計時排除（他們的作答多半是測試） */
export function isStaff(account: Pick<Account, "roles">): boolean {
  return account.roles.some((r) => r === "admin" || r === "teacher");
}

/** 近 7 天的人數 */
export type WeeklyActivity = {
  /** 開始考的人 */
  started: number;
  /** 交卷的人 */
  submitted: number;
  /** 註冊的人 */
  registered: number;
  /** 開始考、而且那次是他這輩子第 2 次以上的人 */
  returning: number;
};

/**
 * 算近 7 天的人數（都是算人，不是算次；路人算，管理員和老師不算）。
 * @param recent 期間內開始或交卷的作答（期間前開始、期間內交卷的也要給）
 * @param ownersBefore 期間開始前就開始考過的人（重複無妨）
 * @param accounts 所有帳號（用來找註冊時間、排除管理員和老師）
 */
export function weeklyActivity(input: {
  now: Date;
  recent: readonly Attempt[];
  ownersBefore: readonly AttemptOwner[];
  accounts: readonly Account[];
}): WeeklyActivity {
  const { now } = input;
  const since = activitySince(now).getTime();
  const end = now.getTime();
  const inWindow = (d: Date | null) =>
    d !== null && d.getTime() >= since && d.getTime() <= end;

  const staff = new Set(input.accounts.filter(isStaff).map((a) => a.id));
  const counted = (o: AttemptOwner) =>
    o.accountId === null || !staff.has(o.accountId) ? ownerKey(o) : null;

  const started = new Set<string>();
  const submitted = new Set<string>();
  const returning = new Set<string>();

  // 每個人最早的作答時間（期間前就考過的人當作最早）
  const firstStart = new Map<string, number>();
  for (const o of input.ownersBefore) {
    const k = ownerKey(o);
    if (k !== null) firstStart.set(k, -Infinity);
  }
  for (const a of input.recent) {
    const k = ownerKey(a);
    if (k === null || a.startedAt.getTime() > end) continue;
    const t = a.startedAt.getTime();
    if (!firstStart.has(k) || t < (firstStart.get(k) as number)) firstStart.set(k, t);
  }

  for (const a of input.recent) {
    const k = counted(a);
    if (k === null) continue;
    if (inWindow(a.startedAt)) {
      started.add(k);
      if ((firstStart.get(k) as number) < a.startedAt.getTime()) returning.add(k);
    }
    if (inWindow(a.submittedAt)) submitted.add(k);
  }

  const registered = input.accounts.filter(
    (a) => !isStaff(a) && inWindow(a.createdAt),
  ).length;

  return {
    started: started.size,
    submitted: submitted.size,
    registered,
    returning: returning.size,
  };
}
