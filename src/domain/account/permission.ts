import type { Role } from "./role";

/**
 * 功能（權限）。角色之間沒有上下級，每個角色各自勾選能用的功能。
 */
export const PERMISSIONS = [
  "uploadSets", // 上傳題目
  "reviewSets", // 審稿（評估試卷是否合格）
  "setExamAccess", // 設定考卷開放對象（公開／會員）
  "takeExam", // 寫考卷（能寫哪幾張另看考卷的開放對象與擁有，見 examSet/access.ts）
  "takeAllExams", // 考所有上架考卷（合格＋待審，老師退回的不行），不用擁有（#370、#377）
  "viewResult", // 看批改結果（分數與每題對錯）
  "viewAnswerKey", // 看正解（路人要註冊才看得到）
  "keepRecords", // 考試紀錄
  "inviteFriends", // 有自己的邀請連結，朋友註冊就拿考卷（#354）
  "manageRoles", // 管理權限
  "viewReviewLog", // 看審稿紀錄（每位老師審了幾套，算老師費用用）
  "useStudio", // 工作室（#291）：本機審題、重錄錄音片段、打包；正式環境另外整個關掉
] as const;

export type Permission = (typeof PERMISSIONS)[number];

/** 角色 → 功能 對照表（2026-10-19 與 Marsen 確認；2026-10-20 加上設定考卷開放對象；2026-12-06 加上工作室，只有管理員；2026-12-15 老師加上考所有上架考卷；2026-12-22 學生加上邀請朋友） */
export const ROLE_PERMISSIONS: Readonly<Record<Role, readonly Permission[]>> = {
  admin: ["uploadSets", "setExamAccess", "manageRoles", "viewReviewLog", "useStudio"],
  teacher: [
    "reviewSets",
    "takeExam",
    "takeAllExams",
    "viewResult",
    "viewAnswerKey",
    "keepRecords",
  ],
  student: ["takeExam", "viewResult", "viewAnswerKey", "keepRecords", "inviteFriends"],
};

/** 路人（沒登入）能用的功能 */
export const GUEST_PERMISSIONS: readonly Permission[] = ["takeExam", "viewResult"];

/**
 * 一個帳號能用的功能 = 它所有角色的功能加起來。
 * 沒有任何角色的帳號，等同路人。
 */
export function permissionsOf(roles: readonly Role[]): Set<Permission> {
  if (roles.length === 0) return new Set(GUEST_PERMISSIONS);
  return new Set(roles.flatMap((r) => ROLE_PERMISSIONS[r]));
}

export function can(roles: readonly Role[], permission: Permission): boolean {
  return permissionsOf(roles).has(permission);
}
