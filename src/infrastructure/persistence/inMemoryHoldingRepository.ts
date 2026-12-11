import type { NewHolding } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";

type StoredHolding = NewHolding & { releasedAt: Date | null };

/** 記憶體版擁有 repository（只給測試用）。照資料庫的部分唯一索引擋重複的有效擁有。 */
export class InMemoryHoldingRepository implements HoldingRepository {
  private readonly holdings: StoredHolding[] = [];

  async grant(holding: NewHolding): Promise<boolean> {
    const taken = this.holdings.some(
      (h) =>
        h.releasedAt === null &&
        h.accountId === holding.accountId &&
        h.setId === holding.setId &&
        h.scope === holding.scope,
    );
    if (taken) return false;
    this.holdings.push({ ...holding, releasedAt: null });
    return true;
  }

  /** 測試用：放掉某帳號在某題組、範圍的有效擁有（資料庫之後用 released_at） */
  release(accountId: string, setId: string, scope: NewHolding["scope"], at: Date): void {
    for (const h of this.holdings)
      if (
        h.releasedAt === null &&
        h.accountId === accountId &&
        h.setId === setId &&
        h.scope === scope
      )
        h.releasedAt = at;
  }

  /** 測試用：全部的擁有（含已放掉的） */
  all(): StoredHolding[] {
    return this.holdings.map((h) => ({ ...h }));
  }
}
