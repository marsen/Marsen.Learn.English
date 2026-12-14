"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";
import { stripLocale } from "@/domain/i18n/localePath";
import { activeHref, type NavItem } from "@/presentation/lib/navigation";
import { useTranslations } from "next-intl";
import { NavIconSvg } from "./NavIcons";
import { Brand, MenuButton } from "./TopBar";
import { NewExamsBell } from "./NewExamsBell";
import { MOBILE_BAR } from "@/presentation/components/ui/Page";
import { LanguageSwitcher } from "@/presentation/components/LanguageSwitcher";
import type { Role } from "@/domain/account/role";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

type Props = {
  items: NavItem[];
  email: string;
  roles: readonly Role[];
  logout: () => Promise<void>;
};

/** 登入後的側邊欄：只列出這個帳號有權限的頁面。桌機固定在左邊，手機收成上方列＋選單。 */
export function AppSidebar({ items, email, roles, logout }: Props) {
  const t = useTranslations();
  const roleLabel =
    roles.map((r) => t(`roles.${r}`)).join(t("roles.separator")) || t("roles.none");
  // 網址帶語言（/en/admin/sets）：比對側邊欄的路徑前先拿掉語言
  const pathname = stripLocale(usePathname());
  const active = activeHref(items, pathname);
  const [open, setOpen] = useState(false);

  const links = (["learn", "manage"] as const).map((g) => {
    const group = items.filter((i) => i.group === g);
    if (group.length === 0) return null;
    return (
      <div key={g} className="mb-6">
        <p className="mb-2 px-3 text-xs font-medium tracking-wider text-muted-foreground">
          {t(`nav.groups.${g}`)}
        </p>
        <ul className="grid gap-1">
          {group.map((i) => (
            <li key={i.href}>
              <LocaleAnchor
                href={i.href}
                aria-current={active === i.href ? "page" : undefined}
                className={`flex items-center gap-3 rounded-xl px-3 py-3 text-sm transition md:py-2 ${
                  active === i.href
                    ? "bg-primary-soft font-medium text-heading"
                    : "text-foreground/80 hover:bg-muted"
                }`}
              >
                <NavIconSvg name={i.icon} />
                {t(`nav.items.${i.icon}`)}
              </LocaleAnchor>
            </li>
          ))}
        </ul>
      </div>
    );
  });

  const logoutButton = (
    // data-logout：考試中登出時，離開提醒認得出來，順便清掉這次的暫存答案
    <form action={logout} data-logout>
      <button
        type="submit"
        className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm text-muted-foreground hover:bg-muted md:py-2"
      >
        <LogoutIcon />
        {t("nav.logout")}
      </button>
    </form>
  );

  const account = (
    <div className="px-3">
      <p className="truncate text-sm font-medium text-heading" title={email}>
        {email}
      </p>
      <p className="text-xs text-muted-foreground">{roleLabel}</p>
    </div>
  );

  return (
    <>
      {/* 桌機：品牌在上，帳號和登出在下；語言切換在內容區的上方列（DesktopTopBar） */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-border bg-surface/70 px-3 py-6 md:flex">
        <div className="mb-8 px-3">
          <Brand href="/" />
        </div>
        <nav className="flex-1 overflow-y-auto">{links}</nav>
        <div className="grid gap-2 border-t border-border pt-4">
          {account}
          {logoutButton}
        </div>
      </aside>

      {/* 手機：上方列放品牌、新考卷通知（學生才有）、語言、選單（共用 MOBILE_BAR）；選單打開時導覽在上，帳號和登出放最下（跟電腦一致，免得誤點登出）。考試中（專注模式）藏起來。
          sticky 也是新考卷面板的定位基準：手機的面板對齊這整條頂列，不是對齊鈴鐺（NewExamsBell 的 PANEL） */}
      <div className="sticky top-0 z-30 border-b border-border bg-background/90 backdrop-blur md:hidden exam-focus:hidden">
        <div className={MOBILE_BAR}>
          <Brand href="/" />
          <div className="flex shrink-0 items-center gap-1">
            <NewExamsBell />
            <LanguageSwitcher />
            <MenuButton open={open} onToggle={() => setOpen((o) => !o)} />
          </div>
        </div>
        {/* 關著時用 hidden 藏起來（不拿掉），伺服器端畫出來的 HTML 就看得到順序，單元測試靠這個驗 */}
        <div hidden={!open} className="border-t border-border px-3 py-4">
          <nav onClick={() => setOpen(false)}>{links}</nav>
          <div className="grid gap-2 border-t border-border pt-4">
            {account}
            {logoutButton}
          </div>
        </div>
      </div>
    </>
  );
}

function LogoutIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-5 w-5 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l-5-5 5-5M5 12h11" />
    </svg>
  );
}
