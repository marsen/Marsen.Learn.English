import { describe, expect, it } from "vitest";
import {
  examSliceOf,
  isStudioId,
  pickBlock,
  retakeBlock,
  sliceAt,
  type Slice,
  type Take,
} from "./slice";
import { paceOf, wordCount } from "./pace";
import { issuesOf } from "./issues";

const take = (n: number, over: Partial<Take> = {}): Take => ({
  n,
  seed: (n - 1) * 3,
  seconds: 2,
  ok: true,
  why: null,
  score: 0,
  heard: null,
  at: null,
  outdated: false,
  audio: true,
  ...over,
});

const slice = (id: string, over: Partial<Slice> = {}): Slice => ({
  id,
  turn: id.split("-")[0],
  kind: "say",
  speaker: "A",
  voice: "breeze-x",
  engine: "breeze",
  text: "one two three four five six",
  start: 0,
  end: 2,
  long: false,
  gone: false,
  selected: 1,
  takes: [take(1)],
  section: null,
  ...over,
});

describe("retakeBlock", () => {
  it("應該擋下旁白、Kokoro 的聲音、不見了的片段，其他的可以重錄", () => {
    expect(retakeBlock(slice("intro-1", { kind: "announce", engine: "kokoro" }))).toBe(
      "announce",
    );
    expect(retakeBlock(slice("t1-1", { engine: "kokoro" }))).toBe("kokoro");
    expect(retakeBlock(slice("t1-1", { gone: true }))).toBe("gone");
    expect(retakeBlock(slice("t1-1"))).toBeNull();
    expect(retakeBlock(slice("t1-2", { kind: "spell", engine: "higgs" }))).toBeNull();
  });
});

describe("pickBlock", () => {
  const s = slice("t1-1", {
    selected: 2,
    takes: [take(1), take(2), take(3, { outdated: true }), take(4, { audio: false })],
  });
  it("應該只讓選沒選過、錄音還在、不是改稿前錄的版本", () => {
    expect(pickBlock(s, 1)).toBeNull();
    expect(pickBlock(s, 2)).toBe("selected");
    expect(pickBlock(s, 3)).toBe("outdated");
    expect(pickBlock(s, 4)).toBe("noAudio");
    expect(pickBlock(s, 9)).toBe("noTake");
  });
});

describe("isStudioId", () => {
  it("應該只收小寫英數和 -，擋掉路徑", () => {
    expect(isStudioId("s1-tour-0002")).toBe(true);
    expect(isStudioId("t10-2")).toBe(true);
    expect(isStudioId("10987537")).toBe(true);
    expect(isStudioId("../etc")).toBe(false);
    expect(isStudioId("a/b")).toBe(false);
    expect(isStudioId("")).toBe(false);
    expect(isStudioId("-x")).toBe(false);
  });
});

describe("examSliceOf", () => {
  it("應該把完整考卷的片段編號拆成段和題組裡的編號", () => {
    expect(examSliceOf("s2-t3-1")).toEqual({ section: 2, slice: "t3-1" });
    expect(examSliceOf("s4-intro-1")).toEqual({ section: 4, slice: "intro-1" });
    expect(examSliceOf("t3-1")).toBeNull();
  });
});

describe("sliceAt", () => {
  it("應該找出錄音正在播的那一片，片段之間的空白不算", () => {
    const xs = [
      slice("t1-1", { start: 1, end: 2 }),
      slice("t1-2", { start: 2.2, end: 3 }),
    ];
    expect(sliceAt(xs, 1.5)).toBe("t1-1");
    expect(sliceAt(xs, 2.1)).toBeNull();
    expect(sliceAt(xs, 2.5)).toBe("t1-2");
  });
});

describe("paceOf", () => {
  const settings = { minWords: 5, tolerance: 0.2 };
  // 6 個字：2.4 秒 = 150 字／分
  const at = (id: string, seconds: number, over: Partial<Slice> = {}) =>
    slice(id, { takes: [take(1, { seconds })], ...over });

  it("應該標出比同一位說話者自己其他句明顯慢的句子（觸發案例：112 字／分）", () => {
    const pace = paceOf(
      [at("t1-1", 6 / (112 / 60)), at("t3-1", 2.4), at("t5-1", 2.4), at("t7-1", 2.5)],
      settings,
    );
    expect(pace.get("t1-1")).toMatchObject({ wpm: 112, flag: "slow" });
    expect(pace.get("t3-1")).toMatchObject({ wpm: 150, flag: null });
  });

  it("應該把太短的句子標不計，不拿來比", () => {
    const pace = paceOf([at("t1-1", 0.5, { text: "Yes, sir." })], settings);
    expect(pace.get("t1-1")).toMatchObject({ words: 2, wpm: null, flag: null });
  });

  it("應該分開比不同的說話者，句子太少的不比", () => {
    const pace = paceOf(
      [
        at("t1-1", 2.4),
        at("t3-1", 2.4),
        at("t5-1", 1.2),
        at("t2-1", 1.2, { speaker: "B" }),
        at("t4-1", 2.4, { speaker: "B" }),
      ],
      settings,
    );
    expect(pace.get("t5-1")?.flag).toBe("fast");
    expect(pace.get("t2-1")).toMatchObject({ wpm: 300, speakerMedian: null, flag: null });
  });

  it("應該把完整考卷不同段的同名說話者分開比", () => {
    const pace = paceOf(
      [
        at("s1-t1-1", 2.4, { section: 1 }),
        at("s1-t3-1", 2.4, { section: 1 }),
        at("s1-t5-1", 2.4, { section: 1 }),
        at("s2-t1-1", 1.2, { section: 2 }),
        at("s2-t3-1", 1.2, { section: 2 }),
        at("s2-t5-1", 1.2, { section: 2 }),
      ],
      settings,
    );
    expect(pace.get("s2-t1-1")).toMatchObject({
      wpm: 300,
      speakerMedian: 300,
      flag: null,
    });
  });

  it("應該不算拼字和旁白", () => {
    const pace = paceOf(
      [at("t1-2", 2, { kind: "spell" }), at("intro-1", 2, { kind: "announce" })],
      settings,
    );
    expect(pace.size).toBe(0);
  });
});

describe("wordCount", () => {
  it("應該把縮寫算一個字", () => {
    expect(wordCount("That's L-A-R-K-I-N, isn't it?")).toBe(9);
    expect(wordCount("I don’t know.")).toBe(3);
  });
});

describe("issuesOf", () => {
  const xs = [
    slice("t1-1", { takes: [take(1, { ok: false, why: "沒念對", heard: "hello" })] }),
    slice("t12-1"),
    slice("t12-2"),
  ];
  it("應該把錄音檢查沒過標在那一片", () => {
    const m = issuesOf(xs, null);
    expect(m.bySlice.get("t1-1")).toEqual([
      { kind: "check", why: "沒念對", heard: "hello" },
    ]);
  });

  it("應該把聽錄音作答的問題標在那一輪的第一片，完整考卷的 s1- 前綴也對得到", () => {
    const m = issuesOf(xs, {
      stale: false,
      wrong: [
        {
          questionNumber: 3,
          check: "L2",
          level: "warn",
          why: "還有可能：Larkin",
          turns: ["s1-t12"],
        },
      ],
      unclear: [{ turn: "t99", what: "聽不清楚" }],
    });
    expect(m.bySlice.get("t12-1")?.[0]).toMatchObject({
      kind: "listen",
      questionNumber: 3,
    });
    expect(m.bySlice.has("t12-2")).toBe(false);
    const exam = issuesOf([slice("s1-t12-1", { turn: "s1-t12", section: 1 })], {
      stale: false,
      wrong: [
        { questionNumber: 3, check: "L2", level: "warn", why: "x", turns: ["s1-t12"] },
      ],
      unclear: [],
    });
    expect(exam.bySlice.has("s1-t12-1")).toBe(true);
    expect(m.unplaced).toEqual([
      { kind: "listen", check: null, level: null, why: "聽不清楚", questionNumber: null },
    ]);
  });
});
