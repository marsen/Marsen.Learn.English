"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { UnlistingProgress } from "@/domain/examSet/listing";

/**
 * 「下架」按鈕的火藥線（#364）：下架中時底色是藍色，燃燒端有同心圓漣漪往外擴散，灰色從右往左吃掉藍色，
 * 燃燒端（灰色的左緣）有閃爍的亮點；燒完就能同編號覆蓋。樣式在 globals.css 的 fuse-wave、fuse-ripple、fuse-spark。
 * - 總長是 SET_UNLIST_WAIT_SECONDS，從伺服器算好的「已經過多久」接著燒（重新整理不會從頭開始）
 * - 初始寬度只看伺服器給的進度，伺服器和瀏覽器畫出來一樣（不會 hydration 不一致）；載入後才開始動
 * - 燒完把 fusing 改回 false，按鈕文字由呼叫端換回「下架」
 * - 狀態不會自己重設：呼叫端要用下架時間當 key，每次下架重新掛上
 * - progress 是 null（上架、已下架、沒記到下架時間）就不燒，底色照 idleClassName
 * className 只放排版（圓角、間距）。
 */
export function UnlistFuse({
  progress,
  idleClassName,
  className,
  children,
}: {
  progress: UnlistingProgress | null;
  /** 沒在燒時的底色（例如目前是下架的 bg-muted） */
  idleClassName: string;
  className?: string;
  children: (fusing: boolean) => ReactNode;
}) {
  const startPct = progress ? fusePercent(progress) : 100;
  const remainingMs = progress ? Math.max(0, progress.waitMs - progress.elapsedMs) : 0;
  const [burning, setBurning] = useState(false);
  const [done, setDone] = useState(false);

  // 依賴只用數字：父元件重畫時 progress 是新物件，不能因此重設計時器
  const active = progress !== null;
  useEffect(() => {
    if (!active) return;
    // 下一個畫面才改寬度，transition 才會從目前的進度開始
    const frame = requestAnimationFrame(() => setBurning(true));
    const timer = setTimeout(() => setDone(true), remainingMs);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [active, remainingMs]);

  const fusing = progress !== null && !done;
  return (
    <span
      className={`relative inline-flex items-center overflow-hidden ${className ?? ""} ${
        fusing ? "fuse-wave ease-linear" : idleClassName
      }`}
      // 火藥繩的顏色：剛下架是橘色，跟燒的速度一樣慢慢變成紫色（--info），燒完剛好全紫。
      // 中途打開頁面時，從目前進度對應的顏色接著變
      style={
        fusing
          ? {
              backgroundColor: burning
                ? "var(--info)"
                : `color-mix(in oklab, var(--info) ${startPct}%, var(--fuse-start))`,
              transitionProperty: "background-color",
              transitionDuration: burning ? `${remainingMs}ms` : "0ms",
            }
          : undefined
      }
    >
      {fusing && (
        // 同心圓漣漪：從燃燒端一圈圈往外擴散。跟灰色同步移動（灰色左緣＝燃燒端），畫在灰色底下，只露在藍色上
        <span
          aria-hidden="true"
          className="absolute inset-y-0 ease-linear"
          style={{
            left: `${burning ? 0 : 100 - startPct}%`,
            transitionProperty: "left",
            transitionDuration: burning ? `${remainingMs}ms` : "0ms",
          }}
        >
          {RIPPLE_DELAYS.map((d) => (
            <span key={d} className="fuse-ripple" style={{ animationDelay: d }} />
          ))}
        </span>
      )}
      {fusing && (
        <span
          aria-hidden="true"
          className="absolute inset-y-0 right-0 bg-muted ease-linear"
          style={{
            width: `${burning ? 100 : startPct}%`,
            transitionProperty: "width",
            transitionDuration: burning ? `${remainingMs}ms` : "0ms",
          }}
        >
          {/* 燃燒頭：一條細亮線＋一個小圓點 */}
          <span className="fuse-spark absolute inset-y-0 -left-px w-0.5" />
          <span className="fuse-spark absolute top-1/2 -left-1 -mt-1 h-2 w-2 rounded-full" />
        </span>
      )}
      <span className="relative inline-flex items-center">{children(fusing)}</span>
    </span>
  );
}

/** 三圈漣漪錯開出發，看起來是連續一圈接一圈 */
const RIPPLE_DELAYS = ["0s", "0.5s", "1s"];

/** 已經燒掉幾 %（0–100） */
export function fusePercent(p: UnlistingProgress): number {
  if (p.waitMs <= 0) return 100;
  return Math.min(100, Math.max(0, (p.elapsedMs / p.waitMs) * 100));
}
