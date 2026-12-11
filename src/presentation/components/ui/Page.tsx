import { LocaleLink } from "@/presentation/components/LocaleLink";
import type { ReactNode } from "react";

/**
 * 手機（md 以下）網站頂列的共用排法：高 56px、左邊品牌、右邊語言和動作。
 * 首頁、路人、登入後、登入頁四種頂列都用這個，換頁時高度和品牌位置不會跳；電腦各自用 md: 蓋回原本的排法。
 */
export const MOBILE_BAR = "flex h-14 items-center justify-between gap-1 pr-2 pl-5";

/**
 * 頁面外框與標題。新頁面用 <Page> 包起來、<PageHeader> 放標題，
 * 寬度只有四種，不要自己寫 max-w。xl 給欄位多的管理表格。
 */
const WIDTHS = {
  sm: "max-w-2xl",
  md: "max-w-3xl",
  lg: "max-w-5xl",
  xl: "max-w-7xl",
} as const;

export function Page({
  width = "md",
  children,
}: {
  width?: keyof typeof WIDTHS;
  children: ReactNode;
}) {
  return (
    <main className={`mx-auto w-full ${WIDTHS[width]} flex-1 px-4 py-6 md:py-12`}>
      {children}
    </main>
  );
}

export function PageHeader({
  title,
  description,
  back,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  /** 上一層：{ href, label } */
  back?: { href: string; label: ReactNode };
  /** 標題右邊的按鈕 */
  actions?: ReactNode;
}) {
  return (
    <header className="mb-8">
      {back && (
        <LocaleLink href={back.href} className="text-sm text-muted-foreground underline">
          ← {back.label}
        </LocaleLink>
      )}
      <div
        className={`flex flex-wrap items-center justify-between gap-3 ${back ? "mt-4" : ""}`}
      >
        <h1 className="font-display text-2xl font-semibold">{title}</h1>
        {actions}
      </div>
      {description && (
        <div className="mt-1 text-sm text-muted-foreground">{description}</div>
      )}
    </header>
  );
}

/**
 * 置中的小卡片頁（登入）；corner 放在畫面右上角（例如語言切換）。
 * brand 只在手機顯示：跟 corner 排成和其他頁一樣的頂列（MOBILE_BAR），讓人點回首頁。
 * back 只在電腦顯示：左上角的「← 回首頁」文字連結（手機已經有 brand）。
 * 手機沒有卡片外框、內容靠上（緊接在頂列下面），鍵盤跳出來也不會蓋到；電腦才是置中的卡片。
 */
export function CardPage({
  title,
  description,
  corner,
  brand,
  back,
  children,
}: {
  title: ReactNode;
  description?: ReactNode;
  corner?: ReactNode;
  brand?: ReactNode;
  /** 電腦左上角的上一層連結：{ href, label } */
  back?: { href: string; label: ReactNode };
  children: ReactNode;
}) {
  return (
    <main className="relative flex flex-1 justify-center px-5 pt-20 pb-10 md:items-center md:px-4 md:py-20">
      {(corner || brand || back) && (
        <div
          className={`absolute inset-x-0 top-0 ${MOBILE_BAR} md:inset-x-3 md:top-3 md:h-auto md:p-0`}
        >
          {brand && <div className="min-w-0 md:hidden">{brand}</div>}
          {back && (
            <LocaleLink
              href={back.href}
              className="text-sm text-muted-foreground underline max-md:hidden"
            >
              ← {back.label}
            </LocaleLink>
          )}
          {corner && <div className="ml-auto">{corner}</div>}
        </div>
      )}
      <div className="w-full max-w-sm md:rounded-2xl md:border md:border-border md:bg-surface md:p-8">
        <h1 className="font-display text-2xl font-semibold">{title}</h1>
        {description && (
          <p className="mt-1 mb-6 text-sm text-muted-foreground">{description}</p>
        )}
        {children}
      </div>
    </main>
  );
}
