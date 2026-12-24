import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";

/**
 * 只能從 main 部署（marsen/Marsen.Backlog#403）：手動觸發可以選任何分支，
 * 所以 deploy job 的第一步要先擋掉不是 main 的，後面才拿程式、跑 migration、部署。
 */
const workflow = readFileSync(".github/workflows/deploy.yml", "utf8");

/** deploy job 的每一步（拿掉整行註解，被註解掉的檢查不算數） */
const steps = workflow
  .replace(/^\s*#.*\n/gm, "")
  .split(/^    steps:\n/m)[1]
  .split(/^(?=      - )/m);

describe("只能從 main 部署", () => {
  it("應該在第一步就擋下不是 main 的，比對完整的 ref", () => {
    expect(steps[0]).toMatch(
      /if \[ "\$GITHUB_REF" != "refs\/heads\/main" \]; then\n(?:.*\n)*?\s*exit 1\n\s*fi\b/,
    );
  });

  it("應該每次都執行檢查，失敗就停（沒有 if 或 continue-on-error）", () => {
    expect(steps[0]).not.toMatch(/^\s*(?:- )?(?:if|continue-on-error)\s*:/m);
  });
});
