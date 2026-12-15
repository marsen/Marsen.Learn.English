import { can } from "@/domain/account/permission";
import type { Role } from "@/domain/account/role";
import { isUnlockable } from "@/domain/collection/pool";
import type { ExamSet } from "./examSet";

/**
 * 誰能寫哪一張考卷（#370 起要擁有）：
 * - 要有「寫考卷」權限（只有管理員角色的帳號沒有）
 * - 已刪除（deletedAt 有值）、下架（unlisted）：誰都不能寫
 * - public（全站唯一、免費試卷用）：誰都能寫，不看審稿狀態、不看擁有
 * - members（上架）：
 *   - 有「考所有上架考卷」權限（老師）：在可解鎖池條件內的都能寫（合格＋待審，#377），不用擁有；
 *     跟學生用同一個條件，學生拿得到的老師一定考得到
 *   - 其他會員：要擁有，而且考卷在可解鎖池的條件內（待審的可以、老師退回的不行，見 collection/pool.ts）
 * 沒登入、或登入但沒有任何角色，都算路人（roles 為空），路人的 holds 一律傳 false。
 * holds 必填：每個呼叫點都要明確說這個帳號有沒有擁有這張。
 */
export function canTake(
  roles: readonly Role[],
  set: Pick<ExamSet, "status" | "access"> & Partial<Pick<ExamSet, "deletedAt">>,
  holds: boolean,
): boolean {
  if (!can(roles, "takeExam")) return false;
  if (set.deletedAt) return false;
  if (set.access === "unlisted") return false;
  if (set.access === "public") return true;
  if (!isUnlockable(set)) return false;
  if (can(roles, "takeAllExams")) return true;
  return roles.length > 0 && holds;
}

/**
 * 看得到題組清單（含下架的）的角色：管理員（上傳）、老師（審稿）。
 * 這些人打開下架的考卷時，考卷頁可以明講「下架了」（他們在 Sets 頁本來就看得到這張）；
 * 其他人只說「不能考」，不分不存在、下架、沒擁有（#335）。
 */
export function seesUnlisted(roles: readonly Role[]): boolean {
  return can(roles, "uploadSets") || can(roles, "reviewSets");
}
