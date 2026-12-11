import type { Attempt } from "./attempt";
import type { GradeResult } from "./grading";

/** 作答儲存的 port。 */
export interface AttemptRepository {
  create(input: {
    setId: string;
    accountId: string | null;
    guestId: string | null;
    startedAt: Date;
  }): Promise<Attempt>;
  findById(id: string): Promise<Attempt | null>;
  /** 交卷（含批改結果）：只有還沒交卷時才寫入；已交卷回傳 false（原子操作） */
  submit(
    id: string,
    answers: Record<string, string>,
    result: GradeResult,
    at: Date,
  ): Promise<boolean>;
  /** 這個人（帳號，或路人的瀏覽器）還沒交卷的作答 */
  listUnsubmittedByOwner(owner: {
    accountId: string | null;
    guestId: string | null;
  }): Promise<Attempt[]>;
  /** 這套題還沒交卷的作答（所有人的；同編號覆蓋前檢查用，#364） */
  listUnsubmittedBySet(setId: string): Promise<Attempt[]>;
  /** 這套題被寫過幾次（含還沒交卷的） */
  countBySet(setId: string): Promise<number>;
  /** 每套題被寫過幾次（含還沒交卷的）；沒人寫過的 setId 也會有，值是 0 */
  countBySets(setIds: string[]): Promise<Record<string, number>>;
  /** 某個帳號交過卷的作答（新的在前） */
  listSubmittedByAccount(accountId: string): Promise<Attempt[]>;
  /** 把這個瀏覽器（guestId）的路人作答移到帳號名下；回傳移過去的作答 id（新的在前） */
  claimGuestAttempts(guestId: string, accountId: string): Promise<string[]>;
  /** 在 since 之後（含）開始或交卷的作答（統計用） */
  listActiveSince(since: Date): Promise<Attempt[]>;
  /** 在 before 之前開始考過的人（不重複；統計用） */
  listOwnersStartedBefore(
    before: Date,
  ): Promise<{ accountId: string | null; guestId: string | null }[]>;
}
