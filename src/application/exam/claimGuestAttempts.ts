import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";

/**
 * 路人註冊／登入後，把路人作答移到帳號名下（之後就看得到正解、也算進考試紀錄）。
 * guestIds 可以有好幾個來源：申請登入碼的瀏覽器、現在輸入登入碼的瀏覽器。
 * 重複與 null 會略過。回傳移過去的作答 id（新的在前）。
 * 移過去的作答，每套題記一筆擁有（source=trial，#368；已有就略過，重試、連按都安全）。
 */
export class ClaimGuestAttempts {
  constructor(
    private readonly attempts: AttemptRepository,
    private readonly holdings: HoldingRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    accountId: string;
    guestIds: (string | null)[];
  }): Promise<string[]> {
    const guestIds = [...new Set(input.guestIds)].filter((g): g is string => g !== null);
    const ids: string[] = [];
    for (const guestId of guestIds) {
      ids.push(...(await this.attempts.claimGuestAttempts(guestId, input.accountId)));
    }
    const claimed = await Promise.all(
      ids.map(async (id) => ({ id, attempt: await this.attempts.findById(id) })),
    );
    await this.grantHoldings(
      input.accountId,
      claimed.flatMap((c) => (c.attempt ? [c.attempt.setId] : [])),
    );
    if (guestIds.length <= 1) return ids;
    return claimed
      .map((c) => ({ id: c.id, t: c.attempt?.startedAt.getTime() ?? 0 }))
      .sort((a, b) => b.t - a.t)
      .map((x) => x.id);
  }

  private async grantHoldings(accountId: string, setIds: string[]): Promise<void> {
    const acquiredAt = this.now();
    for (const setId of new Set(setIds))
      await this.holdings.grant({
        accountId,
        setId,
        scope: "full",
        source: "trial",
        sourceRef: null,
        acquiredAt,
        maxUses: null,
      });
  }
}
