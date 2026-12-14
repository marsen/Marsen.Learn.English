import { describe, it, expect } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * migration 要讓舊版程式還能用（#365，規則在 docs/deploy-cloud-run.md「migration 的規則」）：
 * 自動部署先跑 migration 再上線，中間舊版還在服務；新版部署失敗時舊版也繼續跑。
 * 刪欄位、改名、刪資料表要分兩次上線：第一次先讓程式不再用它，第二次才刪。
 *
 * 第二次的 migration 要在檔案裡註記第一次是哪個 PR／migration（已經上線）：
 *   -- 分兩次上線：<第一次上線的 PR 或 migration，例如 #123、0012_stop_xxx>
 * 沒註記就失敗，避免一次就刪掉舊版還在用的東西。
 */
const DIR = "drizzle";

/** 會讓舊版程式壞掉的語法 */
const BREAKING = /\bDROP\s+COLUMN\b|\bRENAME\b|\bDROP\s+TABLE\b/i;
/** 註記：冒號後面要寫第一次上線是哪個 */
const TWO_STEP_NOTE = /^--[ \t]*分兩次上線[：:][ \t]*\S/m;

/**
 * 註記規則之前就上線的 migration（已在正式資料庫跑過，不改檔案內容）
 */
const ALLOWED: Record<string, string> = {
  "0013_drop_legacy_review_notes.sql":
    "第二次上線：0012_stop_legacy_review_notes 已先讓程式不再用 audio_note、question_notes",
};

const withoutComments = (sql: string) => sql.replace(/--.*$/gm, "");

function breakingWithoutNote(sql: string): boolean {
  return BREAKING.test(withoutComments(sql)) && !TWO_STEP_NOTE.test(sql);
}

describe("migration 分兩次上線", () => {
  it("應該在刪欄位、改名、刪資料表的 migration 註記第一次上線是哪個", () => {
    const bad = readdirSync(DIR)
      .filter((name) => name.endsWith(".sql") && !(name in ALLOWED))
      .filter((name) => breakingWithoutNote(readFileSync(join(DIR, name), "utf8")));
    expect(bad).toEqual([]);
  });

  it("應該擋下沒註記的刪欄位、改名、刪資料表", () => {
    expect(breakingWithoutNote(`ALTER TABLE "a" DROP COLUMN "b";`)).toBe(true);
    expect(breakingWithoutNote(`ALTER TABLE "a" RENAME COLUMN "b" TO "c";`)).toBe(true);
    expect(breakingWithoutNote(`ALTER TABLE "a" RENAME TO "c";`)).toBe(true);
    expect(breakingWithoutNote(`DROP TABLE "a";`)).toBe(true);
  });

  it("應該放行有註記的、或只加東西的 migration", () => {
    expect(
      breakingWithoutNote(`-- 分兩次上線：#123\nALTER TABLE "a" DROP COLUMN "b";`),
    ).toBe(false);
    expect(breakingWithoutNote(`ALTER TABLE "a" ADD COLUMN "b" text;`)).toBe(false);
    expect(breakingWithoutNote(`-- 以後再 drop column\nCREATE TABLE "a" ();`)).toBe(
      false,
    );
  });

  it("應該不接受空白的註記", () => {
    expect(breakingWithoutNote(`-- 分兩次上線：\nALTER TABLE "a" DROP COLUMN "b";`)).toBe(
      true,
    );
  });

  it("應該只對還存在的檔案列例外", () => {
    const files = readdirSync(DIR);
    expect(Object.keys(ALLOWED).filter((name) => !files.includes(name))).toEqual([]);
  });
});
