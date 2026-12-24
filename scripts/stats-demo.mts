// 驗收統計與清理用的假資料（#402），只給 dev（防呆同 pnpm db:seed）。資料：src/infrastructure/seed/statsDemo.ts
//   pnpm stats:demo           塞假資料（重跑會先清掉上次的假資料），印出清理後應該看到什麼
//   pnpm stats:demo --check   清理後核對每一組還剩幾筆
import { neon } from "@neondatabase/serverless";
import { drizzle } from "drizzle-orm/neon-http";
import * as schema from "@/infrastructure/db/schema";
import {
  checkStatsDemo,
  insertStatsDemo,
  statsDemoExpected,
  statsDemoPlan,
} from "@/infrastructure/seed/statsDemo";
import { devTarget } from "./stats/cleanupTarget.mjs";
import { readDevEnvFiles } from "./stats/devEnvFiles.mjs";
import { errorCode } from "./stats/errorCode.mjs";

const fail = (message: string): never => {
  console.error(`\n[stats:demo] ${message}\n`);
  process.exit(1);
};

const args = process.argv.slice(2);
const check = args.length === 1 && args[0] === "--check";
if (args.length > 0 && !check) fail("中止：參數不對，只有 --check");

const target = devTarget(process.env, readDevEnvFiles("stats:demo"));
if (!target.ok) throw fail(`中止：${target.reason}`);

const percent = (rate: number | null) =>
  rate === null ? "—" : `${Number((rate * 100).toFixed(1))}%`;

async function printCheck(db: Parameters<typeof checkStatsDemo>[0]) {
  const rows = await checkStatsDemo(db);
  for (const r of rows)
    console.log(
      `  ${r.ok ? "✓" : "✗"} ${r.label}：塞 ${r.inserted} 筆，剩 ${r.left} 筆，應該剩 ${r.expected} 筆`,
    );
  if (rows.every((r) => r.ok)) console.log("[stats:demo] 全部符合");
  else fail("有不符合的。順序是 pnpm stats:demo → pnpm db:cleanup → 再核對");
}

async function insertAndExplain(db: Parameters<typeof insertStatsDemo>[0]) {
  const now = new Date();
  await insertStatsDemo(db, now);
  const plan = statsDemoPlan();
  console.log("[stats:demo] 塞好了：");
  for (const g of plan.groups)
    console.log(`  ${g.label}：${g.rows} 筆（清理後${g.kept ? "留著" : "刪掉"}）`);
  console.log("\n下一步：pnpm db:cleanup，應該印出：");
  console.log(`  刪登入碼紀錄 ${plan.loginTokensToDelete} 筆`);
  console.log(`  刪路人作答 ${plan.guestAttemptsToDelete} 筆`);
  console.log("\n統計頁 /admin/stats 應該看到（其他月份是 0；dev 有別的資料時會更多）：");
  const { months, sets } = statsDemoExpected(now);
  for (const m of months)
    console.log(
      `  ${m.month}：開考 ${m.started}、交卷 ${m.submitted}、不同瀏覽器 ${m.guestBrowsers}、平均得分率 ${percent(m.averageRate)}、滿分 ${m.perfect}、登入碼寄出 ${m.loginSent}、已使用 ${m.loginUsed}`,
    );
  console.log("  各考卷：");
  for (const s of sets)
    console.log(
      `  ${s.month} ${s.setId}：開考 ${s.started}、交卷 ${s.submitted}、平均得分率 ${percent(s.averageRate)}、滿分 ${s.perfect}`,
    );
}

try {
  const db = drizzle(neon(target.databaseUrl), { schema });
  await (check ? printCheck(db) : insertAndExplain(db));
} catch (e) {
  fail(`失敗：錯誤代碼 ${errorCode(e)}（42P01 是資料表還沒建，先跑 pnpm db:migrate）`);
}
