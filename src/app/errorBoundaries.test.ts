import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";

/**
 * 頁面出錯時的錯誤頁（#346）：error.tsx／global-error.tsx 一定要是瀏覽器端元件，
 * 而且不能把錯誤內容（message、digest）顯示出來，正式環境不能讓使用者看到伺服器的錯誤訊息。
 */
const FILES = [
  "src/app/[locale]/exam/error.tsx",
  "src/app/[locale]/admin/error.tsx",
  "src/app/global-error.tsx",
];

const withoutComments = (src: string) =>
  src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

describe("錯誤頁（error boundary）", () => {
  it.each(FILES)("%s 應該是瀏覽器端元件", (path) => {
    expect(readFileSync(path, "utf8")).toMatch(/^\s*["']use client["']/);
  });

  it.each(FILES)("%s 應該不顯示錯誤內容（message、digest）", (path) => {
    const src = withoutComments(readFileSync(path, "utf8"));
    expect(src).not.toMatch(/\.(message|digest|stack)\b/);
  });
});
