import type { Metadata } from "next";
import en from "../../messages/en.json";
import { AppShell } from "@/app/AppShell";
import { ErrorPage } from "@/presentation/components/ErrorPage";

/** 錯誤頁固定英文（不跟語言），標題直接取英文翻譯檔 */
export const metadata: Metadata = { title: en.errorPage.title, robots: { index: false } };

/**
 * 全站錯誤頁（#335）：網址打錯、頁面呼叫 notFound()（不存在、沒權限一律走這裡）都顯示同一個畫面、同一個狀態碼。
 * 根目錄的 not-found 只被 root layout 包，所以自己套 AppShell（登入的人看得到側邊欄）。
 */
export default function NotFound() {
  return (
    <AppShell>
      <ErrorPage />
    </AppShell>
  );
}
