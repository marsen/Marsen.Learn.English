import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import type { AiVerdict } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { isFullExamPaper } from "@/domain/examSet/fullExam";
import { countAiFindings } from "@/application/examSet/reviewView";
import { startOfMonth } from "@/application/shared/month";

export type PendingSetView = {
  setId: string;
  title: string;
  /** 完整考卷（代號仍是 s1- 開頭，畫面要另外標出來） */
  fullExam: boolean;
  aiVerdict: AiVerdict;
  /** AI 提出的疑點數 */
  findingCount: number;
  uploadedAt: Date;
};

export type TeacherDashboardView = {
  /** 還沒有任何老師審過的題組，最舊的在前面 */
  pending: PendingSetView[];
  /** 這位老師這個月（使用者時區）審了幾套 */
  reviewedThisMonth: number;
};

/** 老師的總覽：有審稿權限才看得到。 */
export class GetTeacherDashboard {
  constructor(private readonly sets: ExamSetRepository) {}

  async execute(input: {
    actor: Account;
    now: Date;
    /** 使用者的時區（IANA 名稱），「這個月」照它切（#363） */
    timeZone: string;
  }): Promise<TeacherDashboardView | null> {
    if (!can(input.actor.roles, "reviewSets")) return null;

    const waiting = (await this.sets.list())
      .filter((s) => s.status === "pending_review")
      .sort((a, b) => a.uploadedAt.getTime() - b.uploadedAt.getTime());

    const pending = await Promise.all(
      waiting.map(async (s) => {
        const secret = await this.sets.findPrivate(s.setId);
        return {
          setId: s.setId,
          title: s.title,
          fullExam: isFullExamPaper(s.paper),
          aiVerdict: s.aiVerdict,
          findingCount: secret ? countAiFindings(secret.provenance) : 0,
          uploadedAt: s.uploadedAt,
        };
      }),
    );

    const reviewedThisMonth = await this.sets.countReviewsBy(
      input.actor.id,
      startOfMonth(input.now, input.timeZone),
    );
    return { pending, reviewedThisMonth };
  }
}
