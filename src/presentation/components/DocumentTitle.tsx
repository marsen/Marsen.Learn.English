"use client";

import { useEffect } from "react";
import { useTranslations } from "next-intl";

/**
 * 切換語言時更新瀏覽器頁籤上的標題。
 * 第一次載入的標題由頁面的 generateMetadata 在伺服器產生，這個元件只負責之後的切換。
 * values：標題裡的參數（例如考卷名稱），要跟 generateMetadata 給的一樣。
 */
export function DocumentTitle({
  id,
  values,
}: {
  id: string;
  values?: Record<string, string | number>;
}) {
  const t = useTranslations();
  const title = t(id, values);
  useEffect(() => {
    document.title = title;
  }, [title]);
  return null;
}
