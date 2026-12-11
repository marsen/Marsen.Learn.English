"use client";

import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

/**
 * ⓘ 說明泡泡：一個 ⓘ 按鈕，旁邊浮出一段說明。
 * - 電腦：滑鼠移上去就顯示、移開就收；用 Tab 聚焦也會顯示
 * - 手機：點一下打開，再點一下（或點旁邊）收起；按 Esc 也會收
 * - 報讀軟體：按鈕有 aria-label，說明文字用 aria-describedby 連到按鈕，收起時也讀得到
 * - 泡泡會自己往左右挪，不超出畫面（手機窄螢幕也一樣）
 * - 泡泡用 fixed 定位，不會被外層的 overflow（表格捲動框、圓角按鈕組）切掉；捲動時收起
 *
 * label 是按鈕的名稱（例如「說明」），children 是說明文字；文字都從翻譯檔來。
 * className 只放排版（間距、對齊）。
 */
export function InfoTip({
  label,
  children,
  className,
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  const [state, setState] = useState<InfoTipState>(INFO_TIP_CLOSED);
  const send = (e: InfoTipEvent) => setState((s) => nextInfoTip(s, e));
  const open = isInfoTipOpen(state);
  const id = useId();
  const wrapRef = useRef<HTMLSpanElement>(null);
  const tipRef = useRef<HTMLSpanElement>(null);
  const [pos, setPos] = useState({ left: 0, top: 0 });

  // 點旁邊、按 Esc 收起
  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) send("dismiss");
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") send("dismiss");
    };
    // 泡泡是 fixed，捲動後會跟 ⓘ 錯開，所以捲動就收（capture：表格自己的捲動框也算）
    const onScroll = () => send("dismiss");
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("scroll", onScroll, true);
    };
  }, [open]);

  // 打開時量位置：泡泡置中對齊 ⓘ，但左右各留 8px 不超出畫面
  useLayoutEffect(() => {
    if (!open || !wrapRef.current || !tipRef.current) return;
    const wrap = wrapRef.current.getBoundingClientRect();
    const tipWidth = tipRef.current.offsetWidth;
    const left = tipLeft(wrap, tipWidth, document.documentElement.clientWidth);
    setPos({ left: wrap.left + left, top: wrap.bottom + 4 });
  }, [open]);

  // 聚焦只在鍵盤（:focus-visible）時打開；手機點一下也會聚焦，開關交給 click
  return (
    <span ref={wrapRef} className={`relative inline-block ${className ?? ""}`}>
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={id}
        onClick={() => send("click")}
        onPointerEnter={(e) => e.pointerType === "mouse" && send("hoverIn")}
        onPointerLeave={(e) => e.pointerType === "mouse" && send("hoverOut")}
        onFocus={(e) => isFocusVisible(e.currentTarget) && send("focusIn")}
        onBlur={() => send("focusOut")}
        className="inline-flex h-5 w-5 cursor-help items-center justify-center rounded-full text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary max-md:-m-3 max-md:h-11 max-md:w-11"
      >
        <span aria-hidden="true">ⓘ</span>
      </button>
      <span
        ref={tipRef}
        id={id}
        role="tooltip"
        style={pos}
        className={`fixed z-50 w-max max-w-[min(16rem,calc(100vw-1rem))] rounded-md bg-foreground px-2.5 py-1.5 text-xs leading-relaxed font-medium text-background shadow-lg ${open ? "" : "hidden"}`}
      >
        {children}
      </span>
    </span>
  );
}

export type InfoTipState = { hover: boolean; focus: boolean; pinned: boolean };
export type InfoTipEvent =
  "hoverIn" | "hoverOut" | "focusIn" | "focusOut" | "click" | "dismiss";

export const INFO_TIP_CLOSED: InfoTipState = {
  hover: false,
  focus: false,
  pinned: false,
};

export const isInfoTipOpen = (s: InfoTipState) => s.hover || s.focus || s.pinned;

/**
 * 開關規則：滑過／鍵盤聚焦就開；點一下「釘住」（滑鼠移開也不收），再點一下收起；
 * 點旁邊、Esc、焦點離開都收。手機沒有滑過，所以就是點一下開、再點一下收。
 */
export function nextInfoTip(s: InfoTipState, e: InfoTipEvent): InfoTipState {
  switch (e) {
    case "hoverIn":
      return { ...s, hover: true };
    case "hoverOut":
      return { ...s, hover: false };
    case "focusIn":
      return { ...s, focus: true };
    case "focusOut":
      return INFO_TIP_CLOSED;
    case "click":
      return s.pinned ? INFO_TIP_CLOSED : { ...s, pinned: true };
    case "dismiss":
      return INFO_TIP_CLOSED;
  }
}

const EDGE = 8;

/** 泡泡相對 ⓘ 外框的 left：置中對齊 ⓘ，左右各留 8px 不超出畫面 */
export function tipLeft(
  wrap: { left: number; width: number },
  tipWidth: number,
  viewportWidth: number,
): number {
  const centered = wrap.left + wrap.width / 2 - tipWidth / 2;
  const max = viewportWidth - EDGE - tipWidth;
  const clamped = Math.max(EDGE, Math.min(centered, max));
  return clamped - wrap.left;
}

function isFocusVisible(el: Element): boolean {
  try {
    return el.matches(":focus-visible");
  } catch {
    return true;
  }
}
