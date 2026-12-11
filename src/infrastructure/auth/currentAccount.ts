import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import type { Account } from "@/domain/account/account";
import { can, type Permission } from "@/domain/account/permission";
import { SESSION_COOKIE, verifySessionToken } from "./session";
import { getAccountRepository } from "@/infrastructure/di/authContainer";
import { localePath } from "@/infrastructure/i18n/localePath";

/** 由 session cookie 取得目前登入的帳號（沒登入或無效則 null）。 */
export async function getCurrentAccount(): Promise<Account | null> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return null;
  const payload = await verifySessionToken(token);
  if (!payload) return null;
  return getAccountRepository().findById(payload.sub);
}

/**
 * 頁面守衛：要登入。沒登入導去 /<語言>/login，登入後回 redirectBack（目前這頁）。
 * redirectBack 不用帶語言：登入後會換成登入頁的語言（#360）。
 */
export async function requireAccount(redirectBack = "/admin"): Promise<Account> {
  const account = await getCurrentAccount();
  if (!account)
    redirect(await localePath(`/login?redirect=${encodeURIComponent(redirectBack)}`));
  return account;
}

/**
 * 頁面守衛：要登入且有這個功能。沒登入導去 /login（登入後回 redirectBack）；
 * 沒有權限顯示共用錯誤頁（#335），跟網址打錯一樣，不透露這頁存在。
 */
export async function requirePermission(
  permission: Permission,
  redirectBack: string,
): Promise<Account> {
  const account = await requireAccount(redirectBack);
  if (!can(account.roles, permission)) notFound();
  return account;
}
