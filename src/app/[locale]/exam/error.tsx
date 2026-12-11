"use client";

import { ErrorPage } from "@/presentation/components/ErrorPage";

/**
 * 考試相關頁出錯（沒預期的例外，#346）時的畫面：同一個共用錯誤頁（#335）。
 * error.tsx 包不到同一層的 layout，所以 AppShell 外框照樣在。
 * 不顯示 error.message／digest：正式環境不能把伺服器的錯誤內容給使用者看。
 */
export default function ExamError() {
  return <ErrorPage />;
}
