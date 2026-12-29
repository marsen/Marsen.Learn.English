import { can } from "@/domain/account/permission";
import { ownsAttempt, setReplacedSince } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import type { AttemptResultView, ResultEvidence } from "./examResult";
import { evidenceByQuestion } from "./resultEvidence";
import { resultPromptsOf, type PromptEntry } from "./resultPrompts";
import { fullExamGradeOf } from "@/domain/examSet/fullExam";

/**
 * 看批改結果：要有「看批改結果」權限，而且是自己的作答（路人只能看自己這個瀏覽器的）。
 * 沒有「看正解」權限（路人）就把正解拿掉：只看得到分數與每題對錯；
 * 逐字稿與依據（含那句在錄音的起訖，#410）也只在有權限時才讀私密部分（沒權限連讀都不讀，資料不會出伺服器）。
 * 題組下架、刪除（刪除標記）後照樣看得到題目、依據、級分（#345）。
 * 看不到一律回 null，不透露作答存不存在。
 */
export class GetAttemptResult {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
  ) {}

  async execute(
    input: ExamTaker & { attemptId: string },
  ): Promise<AttemptResultView | null> {
    const roles = rolesOf(input.actor);
    if (!can(roles, "viewResult")) return null;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || !ownsAttempt(attempt, ownerOf(input))) return null;
    if (!attempt.result || !attempt.submittedAt) return null;
    const set = await this.sets.findForAttempt(attempt.setId);
    const answerKeyVisible = can(roles, "viewAnswerKey");
    // 完整考卷：各段答對幾題、級分都在讀取時算（作答紀錄的形狀和 2.x 一樣）
    // 同一個 set_id 從 2.x 覆蓋成完整考卷時，舊的作答只有部分段落：有段落一題都沒有就不分段、不換算
    const grade = fullExamGradeOf(set?.paper ?? null, attempt.result);
    // 每題的題目（題目卷是考生看得到的內容）。資料庫裡沒有這套題（舊版程式真刪的），或開始作答後被覆蓋上傳過（舊版程式才有覆蓋，題目卷不是當時那份）就不配
    const sameSet = set !== null && !setReplacedSince(attempt, set.uploadedAt);
    const prompts = sameSet ? resultPromptsOf(set.paper) : new Map<string, PromptEntry>();
    // 逐字稿與依據：有「看正解」權限、而且還是當時那份題組才讀私密部分
    const evidence =
      sameSet && answerKeyVisible
        ? evidenceByQuestion(
            (await this.sets.findPrivate(attempt.setId))?.transcript ?? null,
            set.timing,
          )
        : new Map<string, ResultEvidence>();
    return {
      attemptId: attempt.id,
      setId: attempt.setId,
      title: set?.title ?? attempt.setId,
      submittedAt: attempt.submittedAt,
      score: attempt.result.score,
      total: attempt.result.total,
      answerKeyVisible,
      results: attempt.result.results.map((r) => {
        const p = prompts.get(r.questionId);
        const extra = {
          prompt: p?.prompt ?? null,
          section: p?.section ?? null,
          evidence: evidence.get(r.questionId) ?? null,
        };
        return answerKeyVisible
          ? { ...r, ...extra }
          : { ...r, ...extra, expected: null, accepted: [], evidence: null };
      }),
      sections: grade.sections,
      band: grade.band,
    };
  }
}
