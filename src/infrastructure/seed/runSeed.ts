import { seedConfigFrom, type SeedConfig } from "./seedConfig";
import { planSeed, type SeedCandidate, type SeedPlan } from "./seedPlan";
import type { SeedSummary } from "./seedDatabase";

/**
 * dev 種子資料（#384）的流程與防呆順序：
 * 讀設定 → 確認連的是 dev（checkResetTarget）→ 找到來源、合格考卷夠份數 → 才清空資料庫、migration、寫入。
 * 前三步任何一步不過就回 ok: false，reset 不會被呼叫（還沒碰資料庫）。
 * 每一步由呼叫端注入（scripts/db-seed.mts 接真的，測試接假的）。
 */
export type SeedSteps = {
  /** 防呆：#378 的 checkResetTarget（判斷條件不在這裡改） */
  checkTarget: () => { ok: true } | { ok: false; reason: string };
  loadCandidates: (
    resultsDir: string,
  ) => Promise<{ ok: true; candidates: SeedCandidate[] } | { ok: false; reason: string }>;
  /** 清空資料庫＋migration */
  reset: () => Promise<void>;
  seed: (
    config: SeedConfig,
    plan: Extract<SeedPlan, { ok: true }>,
  ) => Promise<SeedSummary>;
  log: (line: string) => void;
};

export type RunSeedResult =
  { ok: true; config: SeedConfig; summary: SeedSummary } | { ok: false; reason: string };

export async function runSeed(
  env: Record<string, string | undefined>,
  mainDir: string,
  steps: SeedSteps,
): Promise<RunSeedResult> {
  const cfg = seedConfigFrom(env, mainDir);
  if (!cfg.ok) return cfg;
  const target = steps.checkTarget();
  if (!target.ok) return target;

  steps.log(`考卷來源：${cfg.config.resultsDir}`);
  const loaded = await steps.loadCandidates(cfg.config.resultsDir);
  if (!loaded.ok) return loaded;
  const plan = planSeed(loaded.candidates);
  for (const s of plan.skipped)
    steps.log(`跳過 ${s.title}（${s.setId}）：${s.problems.join("；")}`);
  if (!plan.ok)
    return { ok: false, reason: `${plan.reason}（來源 ${cfg.config.resultsDir}）` };

  await steps.reset();
  const summary = await steps.seed(cfg.config, plan);
  return { ok: true, config: cfg.config, summary };
}
