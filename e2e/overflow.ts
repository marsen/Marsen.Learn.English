/**
 * 375px 有沒有東西超出畫面寬度（AC-4），在瀏覽器裡跑（page.evaluate）。
 * 要跟 clientWidth（版面寬度＝375）比，不能跟 innerWidth 比：isMobile 時內容比畫面寬，
 * 瀏覽器會把頁面縮小，innerWidth 跟著變大（放 600px 的元素時 scrollWidth、innerWidth 都是 608），永遠不會失敗。
 */
export function pageWidths() {
  const el = document.documentElement;
  return { scrollWidth: el.scrollWidth, clientWidth: el.clientWidth };
}
