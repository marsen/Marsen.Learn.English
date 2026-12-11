import { can } from "@/domain/account/permission";
import { isInProgress, ownsAttempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { ownerOf, rolesOf, type ExamTaker } from "@/application/shared/actor";
import type { AudioStorage, RateLimiter } from "@/application/examSet/ports";
import { audioSourceOf, type AudioSource } from "@/application/examSet/getExamSetAudio";

/**
 * 考試用的錄音：憑作答拿（#345），不再看題組現在能不能考。
 * 全部成立才給：自己的作答（帳號，或路人同一個瀏覽器）、是這套題、還沒交卷、還在期限內。
 * 作答只能由 StartExam 建立（那裡檢查能不能考），所以權限只延續到這次作答結束：
 * 開始後題組下架或刪除，手上這一場照樣聽得完；交卷或過期就拿不到。
 * 不能聽一律回 null（呼叫端回 404，不分原因）。
 */
export class GetAttemptAudio {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly storage: AudioStorage,
    private readonly limiter: RateLimiter,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(
    input: ExamTaker & {
      setId: string;
      attemptId: string;
      requester: string | null;
    },
  ): Promise<AudioSource | null> {
    if (!can(rolesOf(input.actor), "takeExam")) return null;
    const attempt = await this.attempts.findById(input.attemptId);
    if (!attempt || attempt.setId !== input.setId) return null;
    if (!ownsAttempt(attempt, ownerOf(input))) return null;
    const set = await this.sets.findForAttempt(attempt.setId);
    if (!set || !isInProgress(attempt, set.timing.totalSeconds, this.now())) return null;
    return audioSourceOf(this.storage, this.limiter, set.audioKey, input.requester);
  }
}
