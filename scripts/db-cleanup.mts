// 月結統計，再刪過期的登入碼紀錄和路人作答（#402）。規則：src/domain/stats/monthlyStats.ts；設計：docs/402-…/designs/design-stats-cleanup.md
//   pnpm db:cleanup               dev（防呆同 pnpm db:seed）
//   pnpm db:cleanup --production  正式，只有 GitHub Actions（deploy.yml、monthly-cleanup.yml）在 main 上跑得動；不讀任何 .env*
// 只印月份和筆數。這裡不能載入 env.ts（GitHub Actions 裡只有 DATABASE_URL）。
import { neon } from "@neondatabase/serverless";
import { drizzle } from "drizzle-orm/neon-http";
import { RunStatsCleanup, type CleanupStep } from "@/application/stats/runStatsCleanup";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleStatsRepository } from "@/infrastructure/persistence/drizzleStatsRepository";
import { cleanupTarget } from "./stats/cleanupTarget.mjs";
import { readDevEnvFiles } from "./stats/devEnvFiles.mjs";
import { errorCode } from "./stats/errorCode.mjs";

const STEP_NAMES: Record<CleanupStep, string> = {
  closeMonths: "月結",
  loginTokens: "刪登入碼紀錄",
  guestAttempts: "刪路人作答",
};

const target = cleanupTarget(process.argv.slice(2), process.env, () =>
  readDevEnvFiles("cleanup"),
);
if (!target.ok) {
  console.error(`\n[cleanup] 中止：${target.reason}\n`);
  process.exit(1);
}

let step = "連線設定";
try {
  const db = drizzle(neon(target.databaseUrl), { schema });
  const r = await new RunStatsCleanup(new DrizzleStatsRepository(db)).execute({
    now: new Date(),
    onStep: (s) => (step = STEP_NAMES[s]),
  });
  const { closedMonths } = r;
  console.log(
    closedMonths.length > 0
      ? `[cleanup] 月結 ${closedMonths.length} 個月：${closedMonths.join("、")}`
      : "[cleanup] 沒有要月結的月份",
  );
  console.log(`[cleanup] 刪登入碼紀錄 ${r.loginTokensDeleted} 筆`);
  console.log(`[cleanup] 刪路人作答 ${r.guestAttemptsDeleted} 筆`);
} catch (e) {
  // 最外層：不印錯誤物件和訊息，裡面可能有連線字串
  console.error(
    `\n[cleanup] 失敗：停在「${step}」，錯誤代碼 ${errorCode(e)}。已月結的不受影響，再跑一次會接著做\n`,
  );
  process.exit(1);
}
