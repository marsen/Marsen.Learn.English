"use client";

import { useTranslations } from "next-intl";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

/**
 * 在伺服器端元件（頁面）裡放一句「含連結或粗體」的翻譯文字。
 * 翻譯檔裡可以用：<login>…</login>（連到登入頁）、<sets>…</sets>（連到題組清單）、<b>…</b>（粗體）。
 * 例如 "<login>註冊</login>考更多"（登入和註冊是同一頁）
 * 登入連結在手機上把點擊區撐到 44px 高、左右各多 8px（負邊距抵掉，字的位置不變），電腦不變（#359）。
 * 寫法跟 LoginForm「重寄登入碼」連結一樣；再多一處就抽共用常數。
 */
export function RichMsg({ id }: { id: string }) {
  const t = useTranslations();
  return (
    <>
      {t.rich(id, {
        login: (chunks) => (
          <LocaleAnchor
            href="/login"
            className="text-primary underline max-md:-mx-2 max-md:inline-flex max-md:min-h-11 max-md:items-center max-md:px-2"
          >
            {chunks}
          </LocaleAnchor>
        ),
        sets: (chunks) => (
          <LocaleAnchor href="/admin/sets" className="underline">
            {chunks}
          </LocaleAnchor>
        ),
        b: (chunks) => <b>{chunks}</b>,
      })}
    </>
  );
}
