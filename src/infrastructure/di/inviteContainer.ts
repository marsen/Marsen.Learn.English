import type { InviteRepository } from "@/domain/invite/inviteRepository";
import { GetMyInviteCode } from "@/application/invite/getMyInviteCode";
import { RecordInvitation } from "@/application/invite/recordInvitation";
import { ResolveInvite } from "@/application/invite/resolveInvite";
import { CryptoSecretTokens } from "@/infrastructure/auth/cryptoSecretTokens";
import { DrizzleInviteRepository } from "@/infrastructure/persistence/drizzleInviteRepository";
import { getAccountRepository } from "./authContainer";

/** Composition Root（邀請朋友，#354）。資料一律存在資料庫（Drizzle + Neon），本機也一樣。 */
let built: InviteRepository | undefined;

/** 發放規則（examSetContainer）也要看邀請紀錄 */
export function getInviteRepository(): InviteRepository {
  return (built ??= new DrizzleInviteRepository());
}

export function getMyInviteCode(): GetMyInviteCode {
  return new GetMyInviteCode(getInviteRepository(), new CryptoSecretTokens());
}

export function resolveInvite(): ResolveInvite {
  return new ResolveInvite(getInviteRepository(), getAccountRepository());
}

export function recordInvitation(): RecordInvitation {
  return new RecordInvitation(resolveInvite(), getInviteRepository());
}
