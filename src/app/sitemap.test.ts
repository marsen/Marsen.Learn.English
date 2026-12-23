import { beforeEach, describe, expect, it, vi } from "vitest";

const m = vi.hoisted(() => ({ trial: null as { setId: string } | null }));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  getTrialExam: () => ({ execute: async () => m.trial }),
}));

import sitemap from "./sitemap";

const paths = async () => (await sitemap()).map((e) => new URL(e.url).pathname);

beforeEach(() => {
  m.trial = null;
});

describe("sitemap", () => {
  it("沒有公開考卷時，應該列出首頁、考卷清單、隱私權政策的中英文網址", async () => {
    expect(await paths()).toEqual([
      "/zh-TW",
      "/en",
      "/zh-TW/exam",
      "/en/exam",
      "/zh-TW/privacy",
      "/en/privacy",
    ]);
  });

  it("有公開考卷時，應該多列那一份", async () => {
    m.trial = { setId: "s1" };
    expect(await paths()).toContain("/en/exam/s1");
  });
});
