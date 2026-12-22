import type { InviteRepository } from "@/domain/invite/inviteRepository";
import { DrizzleInviteRepository } from "@/infrastructure/persistence/drizzleInviteRepository";

/** Composition Root（邀請朋友，#354）。資料一律存在資料庫（Drizzle + Neon），本機也一樣。 */
let built: InviteRepository | undefined;

/** 發放規則（examSetContainer）也要看邀請紀錄 */
export function getInviteRepository(): InviteRepository {
  return (built ??= new DrizzleInviteRepository());
}
