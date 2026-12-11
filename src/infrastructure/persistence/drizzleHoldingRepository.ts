import type { NewHolding } from "@/domain/collection/holding";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { createDb, type Db } from "@/infrastructure/db/client";
import { examSetHoldings } from "@/infrastructure/db/schema";

export class DrizzleHoldingRepository implements HoldingRepository {
  constructor(private readonly db: Db = createDb()) {}

  async grant(holding: NewHolding): Promise<boolean> {
    // 已有有效的一筆時撞部分唯一索引，什麼都不寫（同時寫入也只會有一筆）
    const rows = await this.db
      .insert(examSetHoldings)
      .values(holding)
      .onConflictDoNothing()
      .returning({ id: examSetHoldings.id });
    return rows.length > 0;
  }
}
