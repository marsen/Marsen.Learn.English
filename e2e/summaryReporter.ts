import type {
  FullResult,
  Reporter,
  TestError,
  TestCase,
  TestResult,
  TestStep,
} from "@playwright/test/reporter";

const SIZE: Record<string, string> = { desktop: "桌面", "mobile-375": "375px" };

/** 拿掉終端機顏色碼 */
const plain = (s: string) => s.replace(/\u001b\[[0-9;]*m/g, "");

/** 出錯的最深一層自己寫的步驟（test.step）；沒有就是步驟外（例如開頁前） */
function failedStep(steps: TestStep[]): TestStep | null {
  for (const s of steps) {
    if (s.category !== "test.step" || !s.error) continue;
    return failedStep(s.steps) ?? s;
  }
  return null;
}

/**
 * 路人主線（#378）跑完的摘要：每個尺寸一行通過／失敗；失敗時寫出哪一步、桌面或 375px、第一行錯誤。
 */
export default class SummaryReporter implements Reporter {
  private lines: string[] = [];
  private failed = 0;

  printsToStdio() {
    return true;
  }

  onTestEnd(test: TestCase, result: TestResult) {
    const project = test.parent.project()?.name ?? "";
    const size = SIZE[project] ?? project;
    if (result.status === "passed") {
      this.lines.push(`  ✓ ${size}：通過`);
      return;
    }
    this.failed += 1;
    const step = failedStep(result.steps);
    const where = step ? step.title : "步驟開始前（開頁面、起網站）";
    const firstLine = plain(result.error?.message ?? result.status).split("\n")[0];
    this.lines.push(`  ✗ ${size}：失敗在「${where}」— ${firstLine}`);
  }

  /** 測試外的錯誤（例如 3378 被佔用、網站起不來） */
  onError(error: TestError) {
    this.failed += 1;
    this.lines.push(
      `  ✗ 起網站或設定失敗（還沒進到桌面／375px 的步驟）— ${plain(error.message ?? "").split("\n")[0]}`,
    );
  }

  onEnd(result: FullResult) {
    console.log("\n======== 路人主線摘要 ========");
    if (this.lines.length === 0) {
      console.log(`  沒有跑到任何測試（${result.status}）`);
      console.log("==============================\n");
      return;
    }
    for (const l of this.lines) console.log(l);
    console.log(
      result.status === "passed" && this.failed === 0
        ? "  結果：通過。截圖在 e2e/.output/<desktop|mobile-375>/"
        : "  結果：失敗。成功的步驟截圖在 e2e/.output/<desktop|mobile-375>/，失敗當下的截圖在 e2e/.output/test-results/",
    );
    console.log("==============================\n");
  }
}
