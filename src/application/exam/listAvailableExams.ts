import { can } from "@/domain/account/permission";
import type { Attempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingSource } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { canTake } from "@/domain/examSet/access";
import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { fullExamGradeOf, sectionTitlesOf } from "@/domain/examSet/fullExam";
import { rolesOf, type Actor } from "@/application/shared/actor";
import type { GrantHoldings } from "@/application/collection/grantHoldings";
import type { AvailableExam, MyExamStats } from "./examResult";

/**
 * 這個人現在能寫的考卷（路人只看得到公開的；學生只看得到擁有的，#370）。
 * 會員看考卷清單時先跑發放規則（註冊送、每週送），同一個請求裡就看得到剛送的。
 * 登入且有考試紀錄權限的人，每張附上自己考過幾次、最高分（完整考卷另附最高級分）；路人不附。
 * 有學生角色的人，擁有的每張附上怎麼來的（#385）；老師也有回填的擁有，但考卷不是靠擁有來的，不附。
 */
export class ListAvailableExams {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly grants: GrantHoldings,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: { actor: Actor }): Promise<AvailableExam[]> {
    const roles = rolesOf(input.actor);
    if (input.actor) await this.grants.visit(input.actor, this.now());
    const [all, mine, owned, sources] = await Promise.all([
      this.sets.list(),
      input.actor && can(roles, "keepRecords")
        ? this.attempts.listSubmittedByAccount(input.actor.id)
        : Promise.resolve([]),
      input.actor
        ? this.holdings.activeSetIds(input.actor.id)
        : Promise.resolve(new Set<string>()),
      input.actor && roles.includes("student")
        ? this.holdings.activeSources(input.actor.id)
        : Promise.resolve(new Map<string, HoldingSource>()),
    ]);
    return all
      .filter((s) => canTake(roles, s, owned.has(s.setId)))
      .map((s) =>
        toAvailableExam(
          s,
          statsOf(
            s,
            mine.filter((a) => a.setId === s.setId),
          ),
          sources.get(s.setId) ?? null,
        ),
      );
  }
}

/** 考卷清單、考卷頁共用的考卷資訊（不含題目）；mine 是自己的成績、source 是怎麼來的，考卷頁都不附 */
export function toAvailableExam(
  s: ExamSet,
  mine: MyExamStats | null = null,
  source: HoldingSource | null = null,
): AvailableExam {
  return {
    setId: s.setId,
    title: s.title,
    questionCount: s.questionCount,
    access: s.access,
    totalSeconds: s.timing.totalSeconds,
    sections: sectionTitlesOf(s.paper),
    mine,
    source,
  };
}

/** 一張考卷上自己的成績；沒交過卷是 null */
function statsOf(set: ExamSet, attempts: Attempt[]): MyExamStats | null {
  const results = attempts.flatMap((a) => (a.result ? [a.result] : []));
  if (results.length === 0) return null;
  const best = results.reduce((a, b) => (b.score > a.score ? b : a));
  const bands = results.flatMap((r) => {
    const band = fullExamGradeOf(set.paper, r).band;
    return band === null ? [] : [band];
  });
  return {
    count: results.length,
    bestScore: best.score,
    total: best.total,
    bestBand: bands.length > 0 ? Math.max(...bands) : null,
  };
}
