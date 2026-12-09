import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, verifySessionToken } from "@/infrastructure/auth/session";

/**
 * 後台路由守衛：沒有有效 session 一律導去 /login（帶 ?redirect= 原本的路徑）。只作用於 /admin/*。
 * 這裡只檢查「有沒有登入」；「有沒有權限」由各頁的 requirePermission 檢查。
 */
export async function proxy(request: NextRequest) {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  const payload = token ? await verifySessionToken(token) : null;
  if (!payload) {
    // 帶上原本要去的頁面，登入後回來（登入頁和登入 action 會再驗是不是站內路徑）
    const login = new URL("/login", request.url);
    login.searchParams.set("redirect", request.nextUrl.pathname + request.nextUrl.search);
    return NextResponse.redirect(login);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/admin/:path*"] };
