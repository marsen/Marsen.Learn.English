import type { Account } from "@/domain/account/account";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingSource } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { newExamsOf } from "@/domain/collection/newExams";
import { canTake } from "@/domain/examSet/access";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";

export type NewExamsView = {
  /**
   * 「新」的考卷（規則送的、還沒開考、現在考得到），照拿到的順序；通知面板列這些。
   * source：怎麼來的（#385），標「新」的地方一起顯示；帳號沒有學生角色是 null
   */
  exams: { setId: string; title: string; source: HoldingSource | null }[];
  /** 還沒看過通知的（頂列紅點的數字）；點開通知面板時拿去記「看過了」 */
  unseenSetIds: string[];
};

const EMPTY: NewExamsView = { exams: [], unseenSetIds: [] };

/**
 * 新考卷（#370 追加）：頂列通知（紅點＋點開的面板）、考卷卡片的「新」標籤用。
 * 只讀，不跑發放規則（發放只在考卷清單、學生總覽）。考不到的（老師退回、刪除）不列。
 */
export class GetNewExams {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
  ) {}

  async execute(input: { actor: Account }): Promise<NewExamsView> {
    const { actor } = input;
    const granted = await this.holdings.activeGrants(actor.id);
    if (granted.length === 0) return EMPTY;
    const [submitted, unsubmitted, all] = await Promise.all([
      this.attempts.listSubmittedByAccount(actor.id),
      this.attempts.listUnsubmittedByOwner({ accountId: actor.id, guestId: null }),
      this.sets.list(),
    ]);
    const started = new Set([...submitted, ...unsubmitted].map((a) => a.setId));
    const takeable = new Map(
      all.filter((s) => canTake(actor.roles, s, true)).map((s) => [s.setId, s]),
    );
    const { fresh, announce } = newExamsOf(
      granted.filter((g) => takeable.has(g.setId)),
      started,
    );
    const isStudent = actor.roles.includes("student");
    return {
      exams: granted
        .filter((g) => fresh.has(g.setId))
        .map((g) => ({
          setId: g.setId,
          title: takeable.get(g.setId)!.title,
          source: isStudent ? g.source : null,
        })),
      unseenSetIds: announce,
    };
  }
}

/** 點開通知面板：記下這幾份看過了，紅點消失（只動自己的擁有） */
export class MarkNewExamsSeen {
  constructor(
    private readonly holdings: HoldingRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: { actor: Account; setIds: readonly string[] }): Promise<void> {
    await this.holdings.markNotified(input.actor.id, input.setIds, this.now());
  }
}
