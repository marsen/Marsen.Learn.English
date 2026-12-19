import { mkdirSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { neon } from "@neondatabase/serverless";
import { guestPlan, type GuestFill, type GuestPlan } from "./guestAnswers";
import { pageWidths } from "./overflow";

/**
 * 路人主線（#378）：考卷清單 → 開考 → 四段翻頁作答 → 交卷頁確認交卷 → 成績頁。桌面與 375px 各跑一遍（playwright.config.ts 的 projects）。
 * 資料由 dev 種子資料重建（scripts/db-seed.mts，跟 pnpm db:seed 同一支，#384）：公開考卷只有一份完整考卷（照標題排序的第 1 份，四段 40 題），
 * 其他是會員才看得到的。編號跟著出題工具的資料走，所以從資料庫找「公開」的那一份（全站只有一張公開，SetExamAccess 保證）。
 * 要填什麼、預期分數從資料庫的答案卡算（guestAnswers.ts，有單元測試）。
 * 不看文字、顏色、樣式，不做截圖比對（AC-8）：找東西用角色＋名稱（考試介面固定英文）、aria-label、連結網址；
 * 分數、作答筆數查資料庫。
 */
const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL 沒設定：請用 pnpm e2e:guest 跑");
const sql = neon(databaseUrl);

let SET_ID = "";
let PLAN: GuestPlan;

test.beforeAll(async () => {
  const rows = await sql`
    SELECT s.set_id, s.paper, p.answers
    FROM exam_sets s JOIN exam_set_privates p ON p.set_id = s.set_id
    WHERE s.access = 'public' AND s.deleted_at IS NULL`;
  expect(rows, "種子資料只有一份公開考卷").toHaveLength(1);
  SET_ID = rows[0].set_id as string;
  PLAN = guestPlan(rows[0].answers, rows[0].paper);
});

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
      const { scrollWidth, clientWidth } = await page.evaluate(pageWidths);
      expect(scrollWidth, "沒有東西超出畫面寬度").toBeLessThanOrEqual(clientWidth);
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
  /** 翻到下一頁：電腦是內容下面的翻頁列，手機是底部列 */
  const nextPage = (to: number | "submit") =>
    isMobile
      ? page
          .getByRole("region", { name: "Test controls" })
          .getByRole("button", { name: to === "submit" ? "Submit ›" : `S${to} ›` })
      : page.getByRole("navigation", { name: "Pages" }).getByRole("button", {
          name: to === "submit" ? "Next: Submit →" : `Next: Section ${to} →`,
        });
  /** 單選題：單選鈕（name＝題目 id）；配對題：下拉選單（aria-label Question n）；填空：輸入框 */
  const radio = (f: GuestFill) =>
    page.locator(`input[type="radio"][name="${f.questionId}"][value="${f.value}"]`);
  const fill = async (f: GuestFill) => {
    if (!f.letter) return question(f.number).fill(f.value);
    if ((await radio(f).count()) > 0) return radio(f).check();
    await question(f.number).selectOption(f.value);
  };
  /** 一題的作答元件（填空、下拉選單或單選鈕）：確認那一段畫出來了 */
  const answerOf = (f: GuestFill) => question(f.number).or(radio(f)).first();
  const expectFilled = async (f: GuestFill) => {
    if (!f.letter) return expect(question(f.number)).toHaveValue(f.value);
    if ((await radio(f).count()) > 0) return expect(radio(f)).toBeChecked();
    await expect(question(f.number)).toHaveValue(f.value);
  };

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
    await see(answerOf(PLAN.pages[0].fills[0]));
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

  await test.step("04 四段翻頁作答", async () => {
    for (const [i, p] of PLAN.pages.entries()) {
      await see(answerOf(p.fills[0]));
      for (const f of p.fills) await fill(f);
      // 手機版輸入框有焦點時底部列會藏起來：先讓輸入框失去焦點
      await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
      for (const f of p.fills) await expectFilled(f);
      await healthy(isMobile);
      await shot(`04-section-${p.section}`);
      const to = PLAN.pages[i + 1]?.section ?? "submit";
      await see(nextPage(to));
      await nextPage(to).click();
    }
  });

  // 交卷頁（ExamSubmitPage）：標題 Submit 的那一區，按 Submit 再確認 Yes, submit
  const submitPage = page
    .locator("section")
    .filter({ has: page.getByRole("heading", { name: "Submit", exact: true }) });
  await test.step("05 交卷、成績頁", async () => {
    await see(submitPage.getByRole("button", { name: "Submit", exact: true }));
    await submitPage.getByRole("button", { name: "Submit", exact: true }).click();
    await page
      .getByRole("alertdialog")
      .getByRole("button", { name: "Yes, submit", exact: true })
      .click();
    await expect(page).toHaveURL(new RegExp(`/exam/result/${attemptId}$`));
    await page.waitForLoadState("load");
    const [row] =
      await sql`SELECT score, total FROM exam_attempts WHERE id = ${attemptId}`;
    expect({ score: row.score, total: row.total }, "成績等於答案卡算出的預期").toEqual(
      PLAN.expected,
    );
    // 成績頁一題一張卡（#334）：40 張都出現
    await expect(page.locator("main ol > li")).toHaveCount(PLAN.expected.total);
    await healthy(isMobile);
    await shot("05-result");
  });
});
