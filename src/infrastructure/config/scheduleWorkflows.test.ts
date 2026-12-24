import { describe, it, expect } from "vitest";
import { existsSync, readFileSync } from "node:fs";

/**
 * 每月清理的排程、看守排程（marsen/Marsen.Backlog#402）：repo 是公開的，
 * 清理的 workflow 拿得到正式資料庫，觸發方式、權限、金鑰放哪裡改錯了要當場知道。
 */
const DIR = ".github/workflows";

/** 讀 workflow，拿掉整行註解（被註解掉的不算數） */
const read = (file: string) =>
  readFileSync(`${DIR}/${file}`, "utf8").replace(/^\s*#.*\n/gm, "");

/** 最外層的一段，例如 on、permissions */
const section = (workflow: string, key: string) =>
  workflow.match(new RegExp(`^${key}:\\n((?:[ \\t]+.*\\n|\\n)*)`, "m"))?.[1] ?? "";

const triggers = (workflow: string) =>
  [...section(workflow, "on").matchAll(/^ {2}(\w+):/gm)].map((m) => m[1]);

const stepsOf = (workflow: string) =>
  workflow.split(/^ {4}steps:\n/m)[1].split(/^(?= {6}- )/m);

const requireMain =
  /if \[ "\$GITHUB_REF" != "refs\/heads\/main" \]; then\n(?:.*\n)*?\s*exit 1\n\s*fi\b/;
const skippable = /^\s*(?:- )?(?:if|continue-on-error)\s*:/m;

describe.each(["monthly-cleanup.yml", "schedule-watch.yml"])("排程 %s", (file) => {
  const workflow = read(file);

  it("應該只有排程和手動兩種觸發（PR、push 不能觸發）", () => {
    expect(triggers(workflow)).toEqual(["schedule", "workflow_dispatch"]);
  });

  it("應該只有讀程式碼的權限，job 也不另外加", () => {
    expect(section(workflow, "permissions").trim()).toBe("contents: read");
    expect(workflow.match(/permissions:/g)).toHaveLength(1);
  });

  it("應該在第一步就擋下不是 main 的，而且每次都執行", () => {
    const [first] = stepsOf(workflow);
    expect(first).toMatch(requireMain);
    expect(first).not.toMatch(skippable);
  });
});

describe("每月清理", () => {
  const workflow = read("monthly-cleanup.yml");

  it("應該只在清理那一步拿得到 DATABASE_URL，沒有用別的 secret", () => {
    const steps = stepsOf(workflow).filter((s) => /DATABASE_URL|secrets/.test(s));
    expect(steps).toHaveLength(1);
    expect(steps[0]).toContain("pnpm db:cleanup --production");
    expect(workflow.match(/secrets\b.*/g)).toEqual(["secrets.DATABASE_URL }}"]);
  });

  it("應該不跑 migration、不部署、不登入 GCP", () => {
    expect(workflow).not.toMatch(/db:migrate|gcloud|google-github-actions|id-token/);
  });

  it("應該不和部署排同一個隊", () => {
    const group = section(workflow, "concurrency");
    expect(group).toContain("group: monthly-cleanup");
    expect(group).not.toContain("deploy-cloud-run");
  });
});

describe("看守排程", () => {
  const workflow = read("schedule-watch.yml");

  it("應該不用任何 secret", () => {
    expect(workflow).not.toMatch(/secrets/);
  });

  it("應該只從環境變數拿手動輸入，不寫進 shell", () => {
    const uses = workflow.split("\n").filter((l) => l.includes("${{"));
    expect(uses.map((l) => l.trim())).toEqual(["QUIET_DAYS: ${{ inputs.quiet_days }}"]);
  });
});

describe("部署後檢查排程", () => {
  it("應該檢查兩個排程，檔名都對得到", () => {
    const step = stepsOf(read("deploy.yml")).find((s) =>
      s.includes("name: Check schedules are enabled"),
    );
    const files = step?.match(/for f in (.*); do/)?.[1].split(" ") ?? [];
    expect(files).toEqual(["monthly-cleanup.yml", "schedule-watch.yml"]);
    for (const f of files) expect(existsSync(`${DIR}/${f}`)).toBe(true);
  });
});
