import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { AppShell } from "@/app/AppShell";
import { ErrorPage } from "@/presentation/components/ErrorPage";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("errorPage");
  return { title: t("title"), robots: { index: false } };
}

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
