"use client";

import { NextIntlClientProvider, useTimeZone, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import en from "../../../messages/en.json";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { ButtonLink, buttonClass } from "@/presentation/components/ui/Button";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";

/**
 * 全站共用的錯誤頁內容（#335）：商業規則處理不了的情況都用這個畫面。
 * 不寫代碼、不寫原因（不分不存在、沒權限），只給回首頁的路。
 * 錯誤頁固定英文、不跟語言切換（外框照舊切換）：只對這一塊包一層英文的 provider。
 * 按鈕用 md（高 48px）。
 */
export function ErrorPage() {
  return (
    <Page width="sm">
      <ErrorContent />
    </Page>
  );
}

/** 錯誤頁的內容（不含外框）：已經在 <Page> 裡的畫面（例如考試頁按開始失敗）直接換成這個 */
export function ErrorContent() {
  const timeZone = useTimeZone();
  return (
    <NextIntlClientProvider
      locale="en"
      messages={{ errorPage: en.errorPage }}
      timeZone={timeZone}
    >
      <ErrorBody />
    </NextIntlClientProvider>
  );
}

function ErrorBody() {
  const t = useTranslations("errorPage");
  return (
    <ErrorLayout title={t("title")} body={t("body")}>
      <DocumentTitle id="errorPage.title" />
      <ButtonLink href="/">{t("home")}</ButtonLink>
    </ErrorLayout>
  );
}

/**
 * root layout 本身壞掉時（global-error，#346）用的錯誤頁：在 LocaleProvider 外面，不能用翻譯 hook，
 * 文字直接取英文翻譯檔（錯誤頁本來就固定英文）。回首頁用一般連結，整頁重新載入把 root layout 重建。
 */
export function StandaloneErrorPage() {
  const { title, body, home } = en.errorPage;
  return (
    <Page width="sm">
      <title>{title}</title>
      <ErrorLayout title={title} body={body}>
        {/* eslint-disable-next-line no-restricted-syntax -- 在 LocaleProvider 外面拿不到語言；回 "/" 由 proxy 導到帶語言的首頁 */}
        <a href="/" className={buttonClass()}>
          {home}
        </a>
      </ErrorLayout>
    </Page>
  );
}

function ErrorLayout({
  title,
  body,
  children,
}: {
  title: string;
  body: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center text-center">
      <HeadphonesIllustration />
      <PageHeader title={title} description={body} />
      {children}
    </div>
  );
}

/** 耳機＋問號的插圖：只用 currentColor 搭配 token 的文字色，不用外部圖檔 */
function HeadphonesIllustration() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 120 120"
      className="mb-6 h-28 w-28 text-muted-foreground"
      fill="none"
      stroke="currentColor"
      strokeWidth="6"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M20 74V62a40 40 0 0 1 80 0v12" />
      <rect x="14" y="70" width="20" height="32" rx="8" />
      <rect x="86" y="70" width="20" height="32" rx="8" />
      <g className="text-primary">
        <path d="M50 52a10 10 0 1 1 14 9c-3 1.5-4 3.5-4 7v2" />
        <circle cx="60" cy="82" r="1.5" fill="currentColor" />
      </g>
    </svg>
  );
}
