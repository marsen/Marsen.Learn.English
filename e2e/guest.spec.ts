import { mkdirSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { neon } from "@neondatabase/serverless";

/**
 * 路人主線（#378）：考卷清單 → 開考 → 作答 → 手動交卷 → 成績頁。桌面與 375px 各跑一遍（playwright.config.ts 的 projects）。
 * 資料由 scripts/e2e/resetDb.mjs 重建：只有一份公開考卷 s1-sample-0001（10 題）。
 * 不看文字、顏色、樣式，不做截圖比對（AC-8）：找東西用角色＋名稱（考試介面固定英文）、aria-label、連結網址；
 * 分數、作答筆數查資料庫。
 */
const SET_ID = "s1-sample-0001";
// 前 7 題填對、後 3 題填錯：成績應該是 7/10
const ANSWERS = [
  "37",
  "Maple Court",
  "Brantwood",
  "07700 123 456",
  "12",
  "Friday",
  "morning",
  "wrong",
  "wrong",
  "wrong",
];
const EXPECTED = { score: 7, total: 10 };

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL 沒設定：請用 pnpm e2e:guest 跑");
const sql = neon(databaseUrl);

const attemptCount = async () => {
  const [row] =
    await sql`SELECT count(*)::int AS n FROM exam_attempts WHERE set_id = ${SET_ID}`;
  return row.n as number;
};

/** 每一步共用的「沒有錯誤畫面」，375px 另檢查沒有東西超出畫面寬度 */
function watchErrors(page: Page) {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`瀏覽器端例外：${e.message}`));
  page.on("response", (r) => {
    const req = r.request();
    if (
      req.isNavigationRequest() &&
      req.frame() === page.mainFrame() &&
      r.status() >= 400
    )
      problems.push(`頁面回 HTTP ${r.status()}：${r.url()}`);
  });
  /** 該出現的東西沒出現時，先說出錯誤（HTTP 狀態、例外），比「找不到元素」好懂 */
  const see = async (locator: Locator) => {
    try {
      await expect(locator).toBeVisible();
    } catch (e) {
      if (problems.length > 0) throw new Error(`錯誤畫面：${problems.join("；")}`);
      throw e;
    }
  };
  const healthy = async (isMobile: boolean) => {
    expect(problems, "沒有錯誤").toEqual([]);
    // Next 的錯誤覆蓋層（開發模式）；開發工具小圖示本身不算
    await expect(page.locator("nextjs-portal [data-nextjs-dialog]")).toHaveCount(0);
    if (isMobile) {
      const { scrollWidth, innerWidth } = await page.evaluate(() => ({
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
      }));
      expect(scrollWidth, "沒有東西超出畫面寬度").toBeLessThanOrEqual(innerWidth);
    }
  };
  return { see, healthy };
}

test("路人主線：清單 → 開考 → 作答 → 交卷 → 成績頁", async ({ page }, testInfo) => {
  const isMobile = testInfo.project.name.startsWith("mobile");
  const shotDir = `e2e/.output/${testInfo.project.name}`;
  mkdirSync(shotDir, { recursive: true });
  const shot = (name: string) =>
    page.screenshot({ path: `${shotDir}/${name}.png`, fullPage: true });
  const { see, healthy } = watchErrors(page);

  // 錄音不播：播完會自動交卷，跟手動交卷互搶，結果會不固定。錄音拿不拿得到另外看 HTTP 狀態
  await page.addInitScript(() => {
    HTMLMediaElement.prototype.play = function () {
      return Promise.resolve();
    };
  });

  const examLink = page.locator(`a[href$="/exam/${SET_ID}"]`);
  const start = page.getByRole("button", { name: "START", exact: true });
  const question = (n: number) => page.getByLabel(`Question ${n}`, { exact: true });

  await test.step("01 考卷清單", async () => {
    await page.goto("/zh-TW/exam");
    await see(examLink);
    await healthy(isMobile);
    await shot("01-exam-list");
  });

  await test.step("02 考試說明", async () => {
    await examLink.click();
    await expect(page).toHaveURL(new RegExp(`/exam/${SET_ID}$`));
    await see(start);
    await healthy(isMobile);
    await shot("02-exam-intro");
  });

  let attemptId = "";
  await test.step("03 開始考試（連按兩次只建一筆作答）", async () => {
    const before = await attemptCount();
    await start.dblclick();
    await see(question(1));
    // 開考的請求都回來之後才數：等一下再數一次，確定沒有第二筆晚到
    await expect.poll(attemptCount).toBe(before + 1);
    await page.waitForTimeout(1_000);
    expect(await attemptCount()).toBe(before + 1);
    const [row] =
      await sql`SELECT id FROM exam_attempts WHERE set_id = ${SET_ID} ORDER BY started_at DESC LIMIT 1`;
    attemptId = row.id as string;
    const audio = await page.request.get(
      `/exam/${SET_ID}/audio?attempt=${encodeURIComponent(attemptId)}`,
    );
    expect(audio.status(), "考試錄音拿得到").toBe(200);
    await healthy(isMobile);
    await shot("03-exam-started");
  });

  const submit = page
    .getByRole("button", { name: "Submit", exact: true })
    .filter({ visible: true });
  await test.step("04 作答", async () => {
    for (const [i, value] of ANSWERS.entries()) await question(i + 1).fill(value);
    // 手機版輸入框有焦點時底部交卷列會藏起來：先讓輸入框失去焦點
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    for (const [i, value] of ANSWERS.entries())
      await expect(question(i + 1)).toHaveValue(value);
    await see(submit);
    await healthy(isMobile);
    await shot("04-answered");
  });

  await test.step("05 交卷、成績頁", async () => {
    page.once("dialog", (d) => void d.accept());
    await submit.click();
    await expect(page).toHaveURL(new RegExp(`/exam/result/${attemptId}$`));
    await page.waitForLoadState("load");
    const [row] =
      await sql`SELECT score, total FROM exam_attempts WHERE id = ${attemptId}`;
    expect({ score: row.score, total: row.total }, "成績等於 seed 預期").toEqual(
      EXPECTED,
    );
    // 成績頁一題一張卡（#334）：10 張都出現
    await expect(page.locator("main ol > li")).toHaveCount(EXPECTED.total);
    await healthy(isMobile);
    await shot("05-result");
  });
});
