import { can } from "@/domain/account/permission";
import { ownsAttempt, setReplacedSince } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import type { AudioStorage, RateLimiter } from "@/application/examSet/ports";
import { audioSourceOf, type AudioSource } from "@/application/examSet/getExamSetAudio";

/**
 * 成績頁聽答案那句的錄音（#410）。條件和成績頁給逐字稿依據（GetAttemptResult）一樣：
 * 看得到正解的人、自己的作答、已交卷、題組還是當時考的那份。下架、刪除（刪除標記）照給（#345）。
 * 考試中的錄音不走這裡（GetAttemptAudio）：這裡只給已交卷的，次數也分開計。
 * 不能聽一律回 null（呼叫端回 404，不分原因）。
 */
export class GetResultAudio {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly storage: AudioStorage,
    private readonly limiter: RateLimiter,
  ) {}

  async execute(
    input: ExamTaker & { attemptId: string; requester: string | null },
  ): Promise<AudioSource | null> {
    // 路人看不到正解：查作答之前就擋
    const roles = rolesOf(input.actor);
    if (!can(roles, "viewResult") || !can(roles, "viewAnswerKey")) return null;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || !ownsAttempt(attempt, ownerOf(input))) return null;
    if (!attempt.result || !attempt.submittedAt) return null;
    const set = await this.sets.findForAttempt(attempt.setId);
    if (!set || setReplacedSince(attempt, set.uploadedAt)) return null;
    return audioSourceOf(
      this.storage,
      this.limiter,
      set.audioKey,
      input.requester,
      "result",
    );
  }
}
