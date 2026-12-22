"use client";

import { useSyncExternalStore } from "react";
import { useTranslations } from "next-intl";
import { CopyButton } from "@/presentation/components/dashboard/CopyButton";
import { Button } from "@/presentation/components/ui/Button";
import { shareWith } from "@/presentation/lib/share";

const noSubscribe = () => () => {};

/** 這個瀏覽器能不能開系統的分享選單；伺服器端不知道，先當不能（不會跟瀏覽器畫的不一致） */
const useCanShare = () =>
  useSyncExternalStore(
    noSubscribe,
    () => typeof navigator.share === "function",
    () => false,
  );

/**
 * 考卷清單上方的「邀請朋友」（#354）：自己的邀請連結、複製、系統分享（支援的裝置才有）。
 * 文字固定，拿滿之後也不變。連結只當文字顯示（可以整段選取），不能點：自己點了會進登入頁。
 */
export function InviteCard({ url, max }: { url: string; max: number }) {
  const t = useTranslations("inviteCard");
  const canShare = useCanShare();
  return (
    <section
      aria-labelledby="invite-card-title"
      className="mb-6 rounded-xl border border-border bg-surface px-4 py-3"
    >
      <h2 id="invite-card-title" className="font-semibold">
        {t("title")}
      </h2>
      <p className="mt-0.5 text-sm text-muted-foreground">{t("description", { max })}</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <p className="min-w-0 basis-full rounded-lg bg-card px-3 py-2 text-sm break-all select-all md:flex-1 md:basis-0">
          {url}
        </p>
        <CopyButton text={url} label={t("copy")} touch />
        {canShare && (
          <Button
            variant="secondary"
            size="sm"
            touch
            onClick={() => shareWith(navigator, { text: t("shareText"), url })}
          >
            {t("share")}
          </Button>
        )}
      </div>
    </section>
  );
}
