/**
 * 在整句裡找出引文的位置（不分大小寫），切成「前面、引文、後面」三段給畫面標亮。
 * 找不到（引文和句子寫法不一樣）回 null，畫面改成另外列出引文。
 */
export function splitQuote(
  text: string,
  quote: string,
): { before: string; match: string; after: string } | null {
  const q = quote.trim();
  if (!q) return null;
  const at = text.toLowerCase().indexOf(q.toLowerCase());
  if (at < 0) return null;
  return {
    before: text.slice(0, at),
    match: text.slice(at, at + q.length),
    after: text.slice(at + q.length),
  };
}
