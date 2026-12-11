"use client";

import { useSyncExternalStore } from "react";
import { formatTime, type TimeFormat, type TimeInput } from "@/presentation/lib/format";

/** 時區不會在頁面開著時改變，不用訂閱 */
const subscribe = () => () => {};
const browserTimeZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;
/** 伺服器不知道使用者在哪個時區，不猜：先放骨架 */
const noTimeZone = () => null;

/** 骨架寬度跟文字差不多（數字等寬），換成時間時不會跳 */
const WIDTH: Record<TimeFormat, string> = {
  dateTime: "w-[11ch]",
  day: "w-[5ch]",
};

/**
 * 用瀏覽器的時區顯示時間（#358）。
 * 伺服器和瀏覽器第一次畫（hydration）都只放閃光骨架，接上之後才換成時間，所以不會 hydration mismatch。
 * value 是時間點（UTC 的 Date 或 ISO 字串）；format：`dateTime` = 10/23 14:05、`day` = 10/23。
 * className 只放排版（間距、對齊）。
 */
export function LocalTime({
  value,
  format = "dateTime",
  className,
}: {
  value: TimeInput;
  format?: TimeFormat;
  className?: string;
}) {
  const timeZone = useSyncExternalStore(subscribe, browserTimeZone, noTimeZone);
  if (!timeZone) {
    return (
      <span
        aria-hidden
        data-skeleton
        className={`skeleton inline-block h-[1em] align-[-0.125em] ${WIDTH[format]} ${className ?? ""}`}
      />
    );
  }
  return (
    <time
      dateTime={new Date(value).toISOString()}
      className={`tabular-nums ${className ?? ""}`}
    >
      {formatTime(value, timeZone, format)}
    </time>
  );
}
