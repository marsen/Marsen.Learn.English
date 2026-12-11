"use client";

import { useTranslations } from "next-intl";
import { NavIconSvg } from "./NavIcons";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

const MARK = {
  /** 電腦也是 32px（登入後側邊欄） */
  md: "",
  /** 電腦放大成 36px（首頁導覽列） */
  lg: "md:h-9 md:w-9",
  /** 電腦不顯示，只有文字（路人上方列） */
  none: "md:hidden",
} as const;

/**
 * 網站頂列的品牌連結：耳機圖示＋站名，所有頂列共用，手機上每頁長得一樣。
 * 手機點擊區至少 44px 高；電腦不加最小高度，維持原本的高度。className 只放排版（間距）。
 */
export function Brand({
  href,
  desktopMark = "md",
  className,
}: {
  href: string;
  desktopMark?: keyof typeof MARK;
  className?: string;
}) {
  const t = useTranslations("common");
  return (
    <LocaleAnchor
      href={href}
      className={`flex min-w-0 max-md:min-h-11 items-center gap-2 font-semibold text-heading ${className ?? ""}`}
    >
      <span
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary-hover ${MARK[desktopMark]}`}
      >
        <NavIconSvg name="exam" />
      </span>
      <span className="truncate">{t("brand")}</span>
    </LocaleAnchor>
  );
}

/** 手機頂列右邊的選單（漢堡）按鈕：44×44 */
export function MenuButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const t = useTranslations("nav");
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-label={t("openMenu")}
      aria-expanded={open}
      className="grid h-11 w-11 place-items-center rounded-lg hover:bg-muted"
    >
      <svg
        viewBox="0 0 24 24"
        className="h-6 w-6"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        strokeLinecap="round"
        aria-hidden="true"
      >
        <path d="M4 7h16M4 12h16M4 17h16" />
      </svg>
    </button>
  );
}
