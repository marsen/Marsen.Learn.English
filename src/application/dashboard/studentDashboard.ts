import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import { canTake } from "@/domain/examSet/access";
import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { nextWeekStartOf } from "@/domain/collection/week";
import type { GrantHoldings } from "@/application/collection/grantHoldings";
import { averageBand, fullExamGradeOf } from "@/domain/examSet/fullExam";
import { trapsOf } from "@/application/examSet/reviewView";
import { SettleOverdueAttempts } from "@/application/exam/settleOverdueAttempts";

export type Recommendation = {
  setId: string;
  title: string;
  questionCount: number;
  /** new：還沒考過；retry：都考過了，挑分數最低的再挑戰 */
  reason: "new" | "retry";
  /** retry 時，這套最好的成績（百分比） */
  bestPercent: number | null;
  /** retry 而且是完整考卷時，這套最高的級分 */
  bestBand: number | null;
};

export type RecentScore = {
  attemptId: string;
  /** 題組已刪除時為 null */
  title: string | null;
  score: number;
  total: number;
  /** 完整考卷才有：級分；單段是 null */
  band: number | null;
  submittedAt: Date;
};

/** 完整考卷的成績：看級分 */
export type FullExamSummary = {
  count: number;
  /** 平均級分（取到 0.5） */
  averageBand: number;
  bestBand: number;
  /** 最近一次的級分 */
  latestBand: number;
};

/** 單段練習（S1 單段）的成績：看答對率 */
export type SectionPracticeSummary = {
  count: number;
  /** 平均答對率（百分比，四捨五入） */
  averagePercent: number;
  /** 最近一次 */
  latest: { score: number; total: number };
};

export type WeakTrap = {
  /** 陷阱類型（例如 spelling），畫面再轉成中文 */
  trap: string;
  wrong: number;
  seen: number;
};

/**
 * 下一份新考卷什麼時候到（#370 每週送）：
 * - next：池子還有，下週一（台灣時間）00:00 起來看就會拿到
 * - allOwned：擁有全部考卷，新考卷上架後再送
 */
export type NextGrant = { kind: "next"; at: Date } | { kind: "allOwned" };

export type StudentDashboardView = {
  recommendation: Recommendation | null;
  /** 能考（擁有的）但還沒考過的張數 */
  notTakenCount: number;
  /** 沒有學生角色（每週送不給）是 null，不顯示 */
  nextGrant: NextGrant | null;
  /** 交卷次數 */
  attemptCount: number;
  /** 完整考卷的成績；沒考過完整考卷是 null（不跟單段混算） */
  fullExams: FullExamSummary | null;
  /** 單段練習的成績；沒考過單段是 null */
  sectionPractice: SectionPracticeSummary | null;
  /** 最近 5 次，舊的在前（畫走勢用） */
  recent: RecentScore[];
  /** 最常錯的題型，錯最多的在前，最多 3 個 */
  weakTraps: WeakTrap[];
};

const percent = (score: number, total: number) =>
  total > 0 ? Math.round((score / total) * 100) : 0;

/**
 * 學生的總覽：有考試紀錄權限才看得到。
 * 先跑發放規則（註冊送、每週送，#370），推薦、還沒考過的張數只算能考的（學生＝擁有的）。
 */
export class GetStudentDashboard {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly grants: GrantHoldings,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: { actor: Account }): Promise<StudentDashboardView | null> {
    if (!can(input.actor.roles, "keepRecords")) return null;
    const now = this.now();
    await this.grants.visit(input.actor, now);
    // 和考試紀錄一致：過期沒交的作答先結算成白卷（#293）
    await new SettleOverdueAttempts(this.sets, this.attempts, this.now).execute({
      accountId: input.actor.id,
      guestId: null,
    });

    const isStudent = input.actor.roles.includes("student");
    const [allSets, submitted, owned, unlockable] = await Promise.all([
      this.sets.list(),
      this.attempts.listSubmittedByAccount(input.actor.id),
      this.holdings.activeSetIds(input.actor.id),
      isStudent ? this.holdings.hasUnlockable(input.actor.id) : Promise.resolve(false),
    ]);
    const done = submitted.filter((a) => a.result !== null);
    // 考過的題組（含已刪除的，#345）：標題、級分照樣算
    const byId = new Map(
      (await this.sets.findManyForAttempts(done.map((a) => a.setId))).map((s) => [
        s.setId,
        s,
      ]),
    );
    const available = allSets.filter((s) =>
      canTake(input.actor.roles, s, owned.has(s.setId)),
    );
    const taken = new Set(done.map((a) => a.setId));
    const notTaken = available.filter((s) => !taken.has(s.setId));

    // 每次作答換算級分：完整考卷有級分，單段（或舊的部分作答、題組已刪）沒有（新的在前）
    const graded = done.map((a) => ({
      attempt: a,
      result: a.result!,
      band: fullExamGradeOf(byId.get(a.setId)?.paper ?? null, a.result!).band,
    }));

    // 每套最好的成績
    const best = new Map<string, { percent: number; band: number | null }>();
    for (const g of graded) {
      const prev = best.get(g.attempt.setId);
      const p = percent(g.result.score, g.result.total);
      best.set(g.attempt.setId, {
        percent: Math.max(prev?.percent ?? 0, p),
        band: g.band === null ? (prev?.band ?? null) : Math.max(prev?.band ?? 0, g.band),
      });
    }

    const recommendation = recommend(notTaken, available, best);

    const recent = graded
      .slice(0, 5)
      .reverse()
      .map((g) => ({
        attemptId: g.attempt.id,
        title: byId.get(g.attempt.setId)?.title ?? null,
        score: g.result.score,
        total: g.result.total,
        band: g.band,
        submittedAt: g.attempt.submittedAt!,
      }));

    return {
      recommendation,
      notTakenCount: notTaken.length,
      // 剛跑過發放規則：池子還有就代表這週已經拿了（或這週才註冊），下一份是下週一
      nextGrant: !isStudent
        ? null
        : unlockable
          ? { kind: "next", at: nextWeekStartOf(now) }
          : { kind: "allOwned" },
      attemptCount: done.length,
      fullExams: fullExamSummary(
        graded.flatMap((g) => (g.band === null ? [] : [g.band])),
      ),
      sectionPractice: sectionPracticeSummary(
        graded.filter((g) => g.band === null).map((g) => g.result),
      ),
      recent,
      weakTraps: await this.weakTraps(done),
    };
  }

  /** 依每一題的陷阱類型，算出錯最多的題型（沒有陷阱的題目不算） */
  private async weakTraps(
    done: {
      setId: string;
      result: { results: { questionId: string; correct: boolean }[] } | null;
    }[],
  ): Promise<WeakTrap[]> {
    const trapsBySet = new Map<string, Map<string, string | null>>();
    const tally = new Map<string, { wrong: number; seen: number }>();
    for (const a of done) {
      if (!trapsBySet.has(a.setId)) {
        const secret = await this.sets.findPrivate(a.setId);
        trapsBySet.set(a.setId, secret ? trapsOf(secret.answers) : new Map());
      }
      const traps = trapsBySet.get(a.setId)!;
      for (const r of a.result?.results ?? []) {
        const trap = traps.get(r.questionId);
        if (!trap || trap === "none") continue;
        const t = tally.get(trap) ?? { wrong: 0, seen: 0 };
        t.seen += 1;
        if (!r.correct) t.wrong += 1;
        tally.set(trap, t);
      }
    }
    return [...tally.entries()]
      .map(([trap, t]) => ({ trap, ...t }))
      .filter((t) => t.wrong > 0)
      .sort((a, b) => b.wrong - a.wrong || b.wrong / b.seen - a.wrong / a.seen)
      .slice(0, 3);
  }
}

/** 完整考卷的級分（新的在前）整理成平均、最高、最近一次 */
function fullExamSummary(bands: number[]): FullExamSummary | null {
  const average = averageBand(bands);
  if (average === null) return null;
  return {
    count: bands.length,
    averageBand: average,
    bestBand: Math.max(...bands),
    latestBand: bands[0],
  };
}

/** 單段練習的成績（新的在前）整理成平均答對率、最近一次 */
function sectionPracticeSummary(
  results: { score: number; total: number }[],
): SectionPracticeSummary | null {
  const latest = results[0];
  if (!latest) return null;
  const score = results.reduce((n, r) => n + r.score, 0);
  const total = results.reduce((n, r) => n + r.total, 0);
  return {
    count: results.length,
    averagePercent: percent(score, total),
    latest: { score: latest.score, total: latest.total },
  };
}

/** 先推還沒考過的（最新上架的）；都考過了就推分數最低的那套再挑戰 */
function recommend(
  notTaken: ExamSet[],
  available: ExamSet[],
  best: Map<string, { percent: number; band: number | null }>,
): Recommendation | null {
  const fresh = notTaken[0];
  if (fresh)
    return {
      setId: fresh.setId,
      title: fresh.title,
      questionCount: fresh.questionCount,
      reason: "new",
      bestPercent: null,
      bestBand: null,
    };
  const retry = [...available].sort(
    (a, b) => (best.get(a.setId)?.percent ?? 0) - (best.get(b.setId)?.percent ?? 0),
  )[0];
  if (!retry) return null;
  return {
    setId: retry.setId,
    title: retry.title,
    questionCount: retry.questionCount,
    reason: "retry",
    bestPercent: best.get(retry.setId)?.percent ?? null,
    bestBand: best.get(retry.setId)?.band ?? null,
  };
}
