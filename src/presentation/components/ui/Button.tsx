import { LocaleLink } from "@/presentation/components/LocaleLink";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes } from "react";

/**
 * 按鈕：全站共用的樣式，新頁面一律用這裡的，不要自己寫 className。
 * - primary：主要動作（送出、開始、上架）
 * - secondary：次要動作（取消、複製、上個月）
 * - success：選中的正面選項（例如審稿的「OK」）
 * - danger：會刪東西的確認動作；選中的「有問題」
 * - dangerSecondary：會刪東西、但還要再確認的第一步（外觀同 secondary，字是紅的）
 * - google：「用 Google 繼續」專用，顏色照 Google 品牌規範（#386）
 *
 * - touch：手機（md 以下）至少 44px 高，手指好點；電腦照原本的 size，外觀不變
 *
 * className 只放排版（間距、對齊），不要放顏色、字級：同一種屬性有兩個 class 時，生效的是 CSS 裡排後面的，不是 className 裡寫後面的。
 */
export type ButtonVariant =
  "primary" | "secondary" | "success" | "danger" | "dangerSecondary" | "google";
export type ButtonSize = "xs" | "sm" | "md";

const BASE =
  "inline-flex items-center justify-center gap-1 rounded-full font-medium whitespace-nowrap transition-colors disabled:pointer-events-none disabled:opacity-60";

const VARIANTS: Record<ButtonVariant, string> = {
  primary: "bg-primary text-primary-foreground hover:bg-primary-hover",
  secondary: "bg-surface text-foreground ring-1 ring-border ring-inset hover:bg-muted",
  success: "bg-accent text-accent-foreground hover:bg-accent-hover",
  danger: "bg-destructive text-destructive-foreground hover:opacity-90",
  dangerSecondary:
    "bg-surface text-destructive ring-1 ring-border ring-inset hover:bg-muted",
  google:
    "bg-google-surface text-google-foreground ring-1 ring-google-border ring-inset hover:shadow-sm",
};

const SIZES: Record<ButtonSize, string> = {
  xs: "px-3 py-1 text-xs",
  sm: "px-4 py-1.5 text-sm",
  md: "px-6 py-2.5",
};

const TOUCH = "max-md:min-h-11";

type Style = {
  variant?: ButtonVariant;
  size?: ButtonSize;
  touch?: boolean;
  className?: string;
};

export function buttonClass({
  variant = "primary",
  size = "md",
  touch,
  className,
}: Style = {}) {
  return [BASE, VARIANTS[variant], SIZES[size], touch && TOUCH, className]
    .filter(Boolean)
    .join(" ");
}

export function Button({
  variant,
  size,
  touch,
  className,
  type = "button",
  ...props
}: Style & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type={type}
      className={buttonClass({ variant, size, touch, className })}
      {...props}
    />
  );
}

/** 長得像按鈕的連結 */
export function ButtonLink({
  href,
  variant,
  size,
  touch,
  className,
  ...props
}: Style & { href: string } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  return (
    <LocaleLink
      href={href}
      className={buttonClass({ variant, size, touch, className })}
      {...props}
    />
  );
}
