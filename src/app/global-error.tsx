"use client";

import { StandaloneErrorPage } from "@/presentation/components/ErrorPage";
import "./globals.css";

/**
 * root layout 本身壞掉時的最後一道錯誤頁（#346）：取代整個 root layout，所以自己寫 html／body、自己載 globals.css。
 * 在 LocaleProvider 外面，用不了翻譯；錯誤頁固定英文（#335），文字直接取英文翻譯檔。
 * 不顯示 error.message／digest：正式環境不能把伺服器的錯誤內容給使用者看。
 */
export default function GlobalError() {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col">
        <StandaloneErrorPage />
      </body>
    </html>
  );
}
