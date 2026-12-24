import { GetMonthlyStats } from "@/application/stats/getMonthlyStats";
import type { StatsRepository } from "@/domain/stats/statsRepository";
import { createDb } from "@/infrastructure/db/client";
import { DrizzleStatsRepository } from "@/infrastructure/persistence/drizzleStatsRepository";

/** Composition Root（每月統計，#402）。清理由部署流程的腳本跑（scripts/db-cleanup.mts），網站只讀。 */
let built: StatsRepository | undefined;

export function getMonthlyStats(): GetMonthlyStats {
  return new GetMonthlyStats((built ??= new DrizzleStatsRepository(createDb())));
}
