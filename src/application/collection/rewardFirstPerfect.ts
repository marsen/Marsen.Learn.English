import type { Attempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { perfectEventKey } from "@/domain/collection/grantRule";
import { isPerfectFullExam } from "@/domain/examSet/fullExam";
import type { Actor } from "@/application/shared/actor";
import type { GrantHoldings } from "./grantHoldings";

/**
 * 第一次交卷 100% 送 1 份考卷（#381）：打開成績頁時跑，不在交卷流程裡。
 * - 不分手動交卷、逾時結算、回來看時補結算：成績頁前面已經結算好，這裡只看存好的作答
 * - 發放失敗（資料庫錯誤）不接，交給最終防線；交卷和成績早就存好，重新整理再跑一次（冪等）
 * - 「第一次」＝這個帳號這份考卷已交卷的作答裡，交卷時間最早的那筆（路人作答認領過來的也算）
 * - 回傳這筆作答有沒有換到滿分送：冪等鍵那一筆存在，而且拿到時間＝這筆的交卷時間
 *   （重新整理、別的作答的成績頁都判得一樣）
 */
export class RewardFirstPerfect {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly grants: GrantHoldings,
  ) {}

  async execute(input: {
    actor: Actor;
    attemptId: string;
  }): Promise<{ granted: boolean }> {
    const none = { granted: false };
    const actor = input.actor;
    if (!actor) return none;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || attempt.accountId !== actor.id) return none;
    if (!attempt.result || !attempt.submittedAt) return none;
    const set = await this.sets.findForAttempt(attempt.setId);
    if (!set) return none;
    const perfectFullExam = isPerfectFullExam(set.paper, attempt.result);
    if (!perfectFullExam) return none;
    const mine = (await this.attempts.listSubmittedByAccount(actor.id)).filter(
      (a) => a.setId === attempt.setId,
    );
    const firstHandIn = earliest(mine)?.id === attempt.id;
    if (!firstHandIn) return none;
    await this.grants.handle({
      type: "handIn",
      accountId: actor.id,
      roles: actor.roles,
      setId: attempt.setId,
      at: attempt.submittedAt,
      perfectFullExam,
      firstHandIn,
    });
    const grant = await this.holdings.findGrant(
      actor.id,
      "perfect",
      `${perfectEventKey(attempt.setId)}#1`,
    );
    return {
      granted:
        grant !== null && grant.acquiredAt.getTime() === attempt.submittedAt.getTime(),
    };
  }
}

/** 交卷時間最早的一筆；同時交卷的再看開始時間、id，結果固定 */
function earliest(attempts: readonly Attempt[]): Attempt | undefined {
  return [...attempts].sort(
    (a, b) =>
      (a.submittedAt?.getTime() ?? 0) - (b.submittedAt?.getTime() ?? 0) ||
      a.startedAt.getTime() - b.startedAt.getTime() ||
      (a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
  )[0];
}
