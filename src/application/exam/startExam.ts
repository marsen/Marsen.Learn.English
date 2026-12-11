import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import { canTake } from "@/domain/examSet/access";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import type { StartExamResult } from "./examResult";
import { toSheetPapers } from "./paperView";
import { SettleOverdueAttempts } from "./settleOverdueAttempts";

/**
 * 開始考一張考卷：建立一次作答，回傳題目卷與時間軸（不含答案）。
 * 開始前先結算這個人過期沒交的作答（當白卷）。
 * 不能考的考卷（不存在、未合格、沒開放給你）一律回 not_available，不透露是哪一種。
 * 登入的人開考時順手記一筆擁有（#368；已有就略過）。能不能考還不看擁有。
 */
export class StartExam {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: ExamTaker & { setId: string }): Promise<StartExamResult> {
    const set = await this.sets.findById(input.setId);
    if (!set || !canTake(rolesOf(input.actor), set))
      return { ok: false, reason: "not_available" };
    const owner = ownerOf(input);
    // 路人一定要有瀏覽器識別，不然交卷後沒有人找得回這次作答
    if (!owner.accountId && !owner.guestId) return { ok: false, reason: "not_available" };

    // 開新考試前，先把這個人過期沒交的作答結算成白卷（#293）
    await new SettleOverdueAttempts(this.sets, this.attempts, this.now).execute(owner);
    // 在建立作答之前寫：寫失敗就不會留下一筆作答卻報錯（#361）；多一筆沒作答的擁有無害
    if (owner.accountId)
      await this.holdings.grant({
        accountId: owner.accountId,
        setId: set.setId,
        scope: "full",
        source: "legacy",
        sourceRef: null,
        acquiredAt: this.now(),
        maxUses: null,
      });
    const attempt = await this.attempts.create({
      setId: set.setId,
      ...owner,
      startedAt: this.now(),
    });
    return {
      ok: true,
      sheet: {
        attemptId: attempt.id,
        setId: set.setId,
        title: set.title,
        ...toSheetPapers(set.paper),
        timing: set.timing,
      },
    };
  }
}
