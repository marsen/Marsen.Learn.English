"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { LANDING } from "@/presentation/content/landing";
import { LanguageSwitcher } from "@/presentation/components/LanguageSwitcher";
import { Brand, MenuButton } from "@/presentation/components/shell/TopBar";
import { MOBILE_BAR } from "@/presentation/components/ui/Page";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

/** 首頁導覽列：桌機橫排，手機收成選單；語言切換在兩種版面都一直看得到 */
export function LandingNav({
  examHref,
  loginHref,
  dashboardHref,
}: {
  examHref: string;
  loginHref: string;
  /** 已登入時給：「登入」換成「我的總覽」，「免費試寫」換成「開始練習」 */
  dashboardHref?: string;
}) {
  const t = useTranslations();
  const account = dashboardHref
    ? { href: dashboardHref, label: t("landing.dashboard") }
    : { href: loginHref, label: t("landing.login") };
  const ctaLabel = dashboardHref ? t("landing.navCtaMember") : t("landing.navCta");
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-30 border-b border-border/70 bg-background/85 backdrop-blur">
      <nav
        className={`mx-auto max-w-6xl ${MOBILE_BAR} md:h-auto md:gap-0 md:px-5 md:py-4`}
      >
        <Brand href="#top" desktopMark="lg" />
        <div className="hidden items-center gap-8 text-sm text-muted-foreground md:flex">
          {LANDING.nav.map((n) => (
            <LocaleAnchor key={n.href} href={n.href} className="hover:text-primary-hover">
              {t(`landing.nav.${n.key}`)}
            </LocaleAnchor>
          ))}
          <LanguageSwitcher />
          <LocaleAnchor href={account.href} className="hover:text-primary-hover">
            {account.label}
          </LocaleAnchor>
          <LocaleAnchor
            href={examHref}
            className="rounded-full bg-primary px-5 py-2 font-medium text-primary-foreground transition hover:scale-105 hover:bg-primary-hover"
          >
            {ctaLabel}
          </LocaleAnchor>
        </div>
        <div className="flex items-center gap-1 md:hidden">
          <LanguageSwitcher />
          <MenuButton open={open} onToggle={() => setOpen((o) => !o)} />
        </div>
      </nav>
      {open && (
        <div className="border-t border-border px-5 pb-5 md:hidden">
          <div className="flex flex-col pt-2">
            {LANDING.nav.map((n) => (
              <LocaleAnchor
                key={n.href}
                href={n.href}
                onClick={() => setOpen(false)}
                className="py-2.5"
              >
                {t(`landing.nav.${n.key}`)}
              </LocaleAnchor>
            ))}
            <LocaleAnchor href={account.href} className="py-2.5">
              {account.label}
            </LocaleAnchor>
            <LocaleAnchor
              href={examHref}
              className="mt-2 rounded-full bg-primary px-5 py-2.5 text-center font-medium text-primary-foreground"
            >
              {ctaLabel}
            </LocaleAnchor>
          </div>
        </div>
      )}
    </header>
  );
}
