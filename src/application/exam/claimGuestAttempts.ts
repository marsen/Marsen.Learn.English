import { latestSubmitted, type Attempt } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";

/**
 * 路人註冊／登入後，把路人作答移到帳號名下（之後就看得到正解、也算進考試紀錄）。
 * guestIds 可以有好幾個來源：申請登入碼的瀏覽器、現在輸入登入碼的瀏覽器。
 * 重複與 null 會略過。
 * 回傳移過去的作答 id（開始時間新的在前），以及登入後要帶去看的結果：
 * 這次移過來的作答裡最近交卷的那份；都還沒交卷就是 null（#335）。
 */
export class ClaimGuestAttempts {
  constructor(private readonly attempts: AttemptRepository) {}

  async execute(input: {
    accountId: string;
    guestIds: (string | null)[];
  }): Promise<{ claimedIds: string[]; showResultOf: string | null }> {
    const guestIds = [...new Set(input.guestIds)].filter((g): g is string => g !== null);
    const ids: string[] = [];
    for (const guestId of guestIds) {
      ids.push(...(await this.attempts.claimGuestAttempts(guestId, input.accountId)));
    }
    const claimed = (
      await Promise.all(ids.map((id) => this.attempts.findById(id)))
    ).filter((a): a is Attempt => a !== null);
    claimed.sort((a, b) => b.startedAt.getTime() - a.startedAt.getTime());
    return {
      claimedIds: claimed.map((a) => a.id),
      showResultOf: latestSubmitted(claimed)?.id ?? null,
    };
  }
}
