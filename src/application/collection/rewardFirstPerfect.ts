import type { Attempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { isPerfectFullExam } from "@/domain/examSet/fullExam";
import type { Actor } from "@/application/shared/actor";
import type { GrantHoldings } from "./grantHoldings";

/**
 * 第一次交卷 100% 送 1 份考卷（#381）：只在**交卷那一刻**判定一次，之後不補送（Marsen 2026-12-19 ③）。
 * - 由 SubmitExam 在這筆作答真的交出去（寫入成功）的那一次呼叫；成績頁、認領、新考卷上架、加角色都不會再跑
 * - 判定用的是當下的狀態：當時的角色（要有學生）、當時的可解鎖池（空了就不送）
 * - 判定結果就是資料庫裡有沒有那一筆（冪等鍵 `set:<setId>#1`）；沒寫就是沒送，不會有人回頭再判
 * - 逾時結算、回來看時補結算一律記白卷（handIn.ts，#293），不會全對，所以不接（PR #94 ①）
 * - 「第一次」＝這個帳號這份考卷已交卷的作答裡，交卷時間最早的那筆
 * - 發放失敗（資料庫錯誤）往外丟；SubmitExam 決定不讓它弄壞交卷
 */
export class RewardFirstPerfect {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly grants: GrantHoldings,
  ) {}

  async execute(input: { actor: Actor; attemptId: string }): Promise<void> {
    const actor = input.actor;
    if (!actor) return;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || attempt.accountId !== actor.id) return;
    if (!attempt.result || !attempt.submittedAt) return;
    const set = await this.sets.findForAttempt(attempt.setId);
    if (!set) return;
    const perfectFullExam = isPerfectFullExam(set.paper, attempt.result);
    if (!perfectFullExam) return;
    const mine = (await this.attempts.listSubmittedByAccount(actor.id)).filter(
      (a) => a.setId === attempt.setId,
    );
    const firstHandIn = earliest(mine)?.id === attempt.id;
    if (!firstHandIn) return;
    await this.grants.handle({
      type: "handIn",
      accountId: actor.id,
      roles: actor.roles,
      setId: attempt.setId,
      at: attempt.submittedAt,
      perfectFullExam,
      firstHandIn,
    });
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
