"use client";

import { useTranslations } from "next-intl";
import { ButtonLink } from "@/presentation/components/ui/Button";
import { LanguageSwitcher } from "@/presentation/components/LanguageSwitcher";
import { MOBILE_BAR } from "@/presentation/components/ui/Page";
import { Brand } from "./TopBar";

/**
 * 路人（沒登入）看考卷時的上方列：品牌、語言、登入（手機上登入按鈕用短的字）。手機考試中（專注模式）藏起來。
 * 手機用共用頂列（MOBILE_BAR、黏頂、品牌有圖示），跟首頁、登入後一樣；電腦維持原本的排法（純文字品牌、不黏頂）。
 */
export function GuestBar() {
  const t = useTranslations();
  return (
    <header className="border-b border-border bg-background/90 max-md:sticky max-md:top-0 max-md:z-30 max-md:backdrop-blur max-md:exam-focus:hidden">
      <div
        className={`mx-auto max-w-5xl ${MOBILE_BAR} md:h-auto md:gap-2 md:px-5 md:py-2`}
      >
        <Brand href="/" desktopMark="none" />
        <div className="flex shrink-0 items-center gap-1 sm:gap-3">
          <LanguageSwitcher />
          <ButtonLink href="/login" size="sm" touch>
            <span className="sm:hidden">{t("nav.login")}</span>
            <span className="hidden sm:inline">{t("nav.loginOrSignup")}</span>
          </ButtonLink>
        </div>
      </div>
    </header>
  );
}
