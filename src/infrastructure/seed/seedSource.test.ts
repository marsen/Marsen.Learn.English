import { rmSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { fakeTests, makeFakeResults } from "./fakeExamResults";
import { loadCandidates } from "./seedSource";

const made: string[] = [];
const results = (...a: Parameters<typeof makeFakeResults>) => {
  const dir = makeFakeResults(...a);
  made.push(dir);
  return dir;
};
afterEach(() => {
  for (const d of made.splice(0)) rmSync(d, { recursive: true, force: true });
});

describe("loadCandidates：讀出題工具打包好的考卷", () => {
  it("每份跑一次上傳檢查，合格的沒有問題，讀出編號和標題", async () => {
    const r = await loadCandidates(results(fakeTests(2)));
    if (!r.ok) throw new Error(r.reason);
    expect(r.candidates).toEqual([
      expect.objectContaining({ setId: "90000001", title: "Test 001", problems: [] }),
      expect.objectContaining({ setId: "90000002", title: "Test 002", problems: [] }),
    ]);
  });

  it("錄音跟 set.json 對不上、缺錄音：列出問題", async () => {
    const r = await loadCandidates(
      results([
        { setId: "90000001", title: "Test 001", broken: "audio" },
        { setId: "90000002", title: "Test 002", broken: "noAudio" },
      ]),
    );
    if (!r.ok) throw new Error(r.reason);
    expect(r.candidates[0].problems.length).toBeGreaterThan(0);
    expect(r.candidates[1].problems).toEqual(["缺 audio.mp3"]);
  });

  it("資料夾不存在：回 ok: false，寫出找的路徑", async () => {
    const missing = join(results([]), "nope");
    const r = await loadCandidates(missing);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.reason).toContain(join(missing, "out", "exams"));
  });
});
