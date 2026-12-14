import type { Role } from "./role";
import { ROLES } from "./role";

/**
 * 帳號管理頁的角色篩選（#376）：全部、各角色、沒有角色。
 * 一個帳號可以有多個角色，會出現在每個符合的分頁裡。
 */
export const ROLE_FILTERS = ["all", ...ROLES, "none"] as const;

export type RoleFilter = (typeof ROLE_FILTERS)[number];

export function matchesRoleFilter(roles: readonly Role[], filter: RoleFilter): boolean {
  if (filter === "all") return true;
  if (filter === "none") return roles.length === 0;
  return roles.includes(filter);
}

/** 每個篩選各有幾個帳號（分頁上的數字） */
export function countByRoleFilter(
  accounts: readonly { roles: readonly Role[] }[],
): Record<RoleFilter, number> {
  return Object.fromEntries(
    ROLE_FILTERS.map((f) => [
      f,
      accounts.filter((a) => matchesRoleFilter(a.roles, f)).length,
    ]),
  ) as Record<RoleFilter, number>;
}
