/** 一段垂直範圍（畫面座標，px）：上緣、下緣 */
export type Span = { top: number; bottom: number };

/** 輸入框離可見範圍邊緣至少留多少 */
const MARGIN = 16;

/**
 * 輸入框（box）要捲多少才會完整落在可見範圍（view）裡：正數往下捲、負數往上捲、0 不用捲。
 * 可見範圍＝頂端狀態列下緣到鍵盤上緣。放不下（輸入框比可見範圍還高）就對齊上緣。
 */
export function scrollDelta(box: Span, view: Span): number {
  if (box.top >= view.top + MARGIN && box.bottom <= view.bottom - MARGIN) return 0;
  const room = view.bottom - view.top;
  const height = box.bottom - box.top;
  if (height + MARGIN * 2 > room) return box.top - view.top - MARGIN;
  // 捲到可見範圍中間
  return box.top + height / 2 - (view.top + room / 2);
}

/** 手機鍵盤升起要一點時間，等它升好再量 */
const KEYBOARD_DELAY_MS = 350;

/**
 * 手機考試時填空輸入框拿到焦點：等鍵盤升起，輸入框被頂端狀態列（data-exam-top）或鍵盤擋住就捲開。
 * 只在手機寬度（小於 md）、考試中（有頂端狀態列）做；電腦、首頁試題不動。
 */
export function keepInView(el: HTMLElement) {
  // 767px＝Tailwind md（48rem＝768px）的前一格，跟 md:／max-md: 的界線一致
  if (!window.matchMedia("(max-width: 767px)").matches) return;
  if (!document.querySelector("[data-exam-top]")) return;
  window.setTimeout(() => {
    if (document.activeElement !== el) return;
    const vv = window.visualViewport;
    const visibleTop = vv?.offsetTop ?? 0;
    const visibleBottom = visibleTop + (vv?.height ?? window.innerHeight);
    const bar = document.querySelector("[data-exam-top]")?.getBoundingClientRect();
    const view = {
      top: Math.max(visibleTop, bar?.bottom ?? 0),
      bottom: visibleBottom,
    };
    const r = el.getBoundingClientRect();
    const dy = scrollDelta({ top: r.top, bottom: r.bottom }, view);
    if (dy !== 0) window.scrollBy({ top: dy });
  }, KEYBOARD_DELAY_MS);
}
