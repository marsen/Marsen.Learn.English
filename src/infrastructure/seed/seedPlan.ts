import type { ExamAccess, ExamSetStatus } from "@/domain/examSet/examSet";

/**
 * dev 種子資料（#384）：挑哪幾份完整考卷、怎麼分配。純函式，不讀檔、不連線。
 * 第 1 份公開（路人主線 e2e 用，#378），中間上架，最後一份上架＋待審。
 * 公開的不在可解鎖池（pool.ts），所以挑 7 份：池子 6 份，學生擁有 2 份＋註冊送 3 份後還剩。
 */

/** 要挑幾份完整考卷 */
export const SEED_EXAM_COUNT = 7;

/** 測試學生已經擁有第幾份（1 起算，照挑出來的順序） */
export const STUDENT_HELD_POSITIONS = [2, 3] as const;

/** 種子帳號：Marsen（email 從設定讀）＋固定的假帳號 */
export const SEED_TEACHER_EMAIL = "seed-teacher@example.com";
export const SEED_STUDENT_EMAIL = "seed-student@example.com";

/** 一份候選考卷：所在資料夾、標題、上傳前檢查（dry run）的問題（空＝合格） */
export type SeedCandidate = {
  dir: string;
  setId: string;
  title: string;
  problems: string[];
};

/** 挑中的一份要變成什麼狀態 */
export type SeedPick = {
  dir: string;
  setId: string;
  title: string;
  status: Extract<ExamSetStatus, "approved" | "pending_review">;
  access: Extract<ExamAccess, "public" | "members">;
};

export type SeedPlan =
  | { ok: true; picks: SeedPick[]; skipped: SeedCandidate[]; studentHolds: string[] }
  | { ok: false; reason: string; skipped: SeedCandidate[] };

const byTitle = (a: SeedCandidate, b: SeedCandidate) =>
  a.title.localeCompare(b.title, "en") || a.setId.localeCompare(b.setId, "en");

/**
 * 照標題排序，取前 SEED_EXAM_COUNT 份合格的；不合格的列在 skipped。
 * 分配：第 1 份公開＋合格，第 2～6 份上架＋合格，第 7 份上架＋待審；測試學生擁有第 2、3 份。
 * 只看排在挑中最後一份之前的候選（之後的沒檢查，不算跳過）。
 */
export function planSeed(candidates: readonly SeedCandidate[]): SeedPlan {
  const sorted = [...candidates].sort(byTitle);
  const good: SeedCandidate[] = [];
  const skipped: SeedCandidate[] = [];
  for (const c of sorted) {
    if (good.length === SEED_EXAM_COUNT) break;
    if (c.problems.length > 0) skipped.push(c);
    else good.push(c);
  }
  if (good.length < SEED_EXAM_COUNT)
    return {
      ok: false,
      reason: `合格的完整考卷只有 ${good.length} 份（找到 ${candidates.length} 份），要 ${SEED_EXAM_COUNT} 份`,
      skipped,
    };
  const picks: SeedPick[] = good.map((c, i) => ({
    dir: c.dir,
    setId: c.setId,
    title: c.title,
    status: i === SEED_EXAM_COUNT - 1 ? "pending_review" : "approved",
    access: i === 0 ? "public" : "members",
  }));
  return {
    ok: true,
    picks,
    skipped,
    studentHolds: STUDENT_HELD_POSITIONS.map((p) => picks[p - 1].setId),
  };
}
