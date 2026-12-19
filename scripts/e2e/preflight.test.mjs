import { describe, expect, it } from "vitest";
import { preflightProblems } from "./preflight.mjs";

const base = { port: 3378, root: "/repo/wt", busyOn: [], lock: { held: false } };

describe("清資料庫前確認網站起得來（#378）", () => {
  it("port 沒人用、目錄裡沒有別的 next dev：沒有問題", () => {
    expect(preflightProblems(base)).toEqual([]);
  });

  it("port 只在 127.0.0.1 被佔用：中止，說出被佔用的位置和怎麼找", () => {
    const [p] = preflightProblems({ ...base, busyOn: ["127.0.0.1"] });
    expect(p).toContain("3378");
    expect(p).toContain("127.0.0.1");
    expect(p).toContain("lsof -nP -iTCP:3378 -sTCP:LISTEN");
  });

  it("port 只在 :: 被佔用：一樣中止", () => {
    expect(preflightProblems({ ...base, busyOn: ["::"] })).toHaveLength(1);
  });

  it("同目錄有別的 next dev：中止，寫出 pid、網址、怎麼關、改在 worktree 跑", () => {
    const [p] = preflightProblems({
      ...base,
      lock: { held: true, pid: 4321, appUrl: "http://localhost:3100" },
    });
    expect(p).toContain("/repo/wt");
    expect(p).toContain("pid 4321");
    expect(p).toContain("http://localhost:3100");
    expect(p).toContain("kill 4321");
    expect(p).toContain("worktree");
  });

  it("鎖被拿著但讀不到是誰：照樣中止，不寫 kill 指令", () => {
    const [p] = preflightProblems({ ...base, lock: { held: true } });
    expect(p).toContain("next dev");
    expect(p).not.toContain("kill");
  });

  it("兩個問題都有：兩則訊息都列出", () => {
    expect(
      preflightProblems({ ...base, busyOn: ["::1"], lock: { held: true, pid: 1 } }),
    ).toHaveLength(2);
  });
});
