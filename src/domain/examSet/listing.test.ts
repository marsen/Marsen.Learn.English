import { describe, expect, it } from "vitest";
import {
  listingStateOf,
  minutesUntilOverwritable,
  overwriteBlockOf,
  unlistedAtAfter,
  unlistingProgressOf,
} from "./listing";

/** 下架後多久才能覆蓋：測試用 60 分（正式環境的值，由 SET_UNLIST_WAIT_SECONDS 設定） */
const UNLISTING_MS = 60 * 60 * 1000;
const listingStateOfW = (...a: [Parameters<typeof listingStateOf>[0], Date]) =>
  listingStateOf(...a, UNLISTING_MS);
const minutesUntilOverwritableW = (
  ...a: [Parameters<typeof minutesUntilOverwritable>[0], Date]
) => minutesUntilOverwritable(...a, UNLISTING_MS);
const overwriteBlockOfW = (...a: [Parameters<typeof overwriteBlockOf>[0], Date]) =>
  overwriteBlockOf(...a, UNLISTING_MS);

const T0 = new Date("2026-12-11T10:00:00Z");
const after = (ms: number) => new Date(T0.getTime() + ms);
const MIN = 60_000;

describe("listingStateOf", () => {
  it("應該把公開、會員都當成上架，不管下架時間", () => {
    expect(listingStateOfW({ access: "public", unlistedAt: null }, T0)).toBe("listed");
    expect(listingStateOfW({ access: "members", unlistedAt: T0 }, T0)).toBe("listed");
  });

  it("應該在下架未滿 1 小時時是下架中", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(listingStateOfW(set, T0)).toBe("unlisting");
    expect(listingStateOfW(set, after(UNLISTING_MS - 1))).toBe("unlisting");
  });

  it("應該在下架剛好滿 1 小時起是已下架", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(listingStateOfW(set, after(UNLISTING_MS))).toBe("unlisted");
    expect(listingStateOfW(set, after(UNLISTING_MS * 5))).toBe("unlisted");
  });

  it("應該把沒記到下架時間的下架題組（新上傳、#364 之前下架的）當成已下架", () => {
    expect(listingStateOfW({ access: "unlisted", unlistedAt: null }, T0)).toBe(
      "unlisted",
    );
  });
});

describe("minutesUntilOverwritable", () => {
  it("應該算出下架中還要幾分鐘，無條件進位", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(minutesUntilOverwritableW(set, T0)).toBe(60);
    expect(minutesUntilOverwritableW(set, after(30 * MIN + 1))).toBe(30);
    expect(minutesUntilOverwritableW(set, after(UNLISTING_MS - 1))).toBe(1);
  });

  it("應該在不是下架中時回 null", () => {
    expect(
      minutesUntilOverwritableW(
        { access: "unlisted", unlistedAt: T0 },
        after(UNLISTING_MS),
      ),
    ).toBeNull();
    expect(
      minutesUntilOverwritableW({ access: "members", unlistedAt: null }, T0),
    ).toBeNull();
  });
});

describe("unlistedAtAfter", () => {
  it("應該在從上架改成下架時記下現在", () => {
    expect(
      unlistedAtAfter({ access: "members", unlistedAt: null }, "unlisted", T0),
    ).toEqual(T0);
    expect(
      unlistedAtAfter({ access: "public", unlistedAt: null }, "unlisted", T0),
    ).toEqual(T0);
  });

  it("應該在本來就下架時保留原本的下架時間（重送不重新計時）", () => {
    const earlier = new Date("2026-12-01T00:00:00Z");
    expect(
      unlistedAtAfter({ access: "unlisted", unlistedAt: earlier }, "unlisted", T0),
    ).toEqual(earlier);
    expect(
      unlistedAtAfter({ access: "unlisted", unlistedAt: null }, "unlisted", T0),
    ).toBeNull();
  });

  it("應該在改成上架、公開時清掉下架時間", () => {
    expect(
      unlistedAtAfter({ access: "unlisted", unlistedAt: T0 }, "members", T0),
    ).toBeNull();
    expect(
      unlistedAtAfter({ access: "unlisted", unlistedAt: T0 }, "public", T0),
    ).toBeNull();
  });
});

describe("overwriteBlockOf", () => {
  const unlisted = { access: "unlisted" as const, unlistedAt: T0, deletedAt: null };

  it("應該擋下已刪除的（#345 規則不變），就算已下架很久", () => {
    expect(
      overwriteBlockOfW({ ...unlisted, deletedAt: T0 }, after(UNLISTING_MS * 10)),
    ).toBe("setDeleted");
  });

  it("應該擋下上架中、下架中的", () => {
    expect(overwriteBlockOfW({ ...unlisted, access: "members" }, T0)).toBe("setListed");
    expect(overwriteBlockOfW({ ...unlisted, access: "public" }, T0)).toBe("setListed");
    expect(overwriteBlockOfW(unlisted, after(UNLISTING_MS - 1))).toBe("setUnlisting");
  });

  it("應該讓已下架的可以覆蓋", () => {
    expect(overwriteBlockOfW(unlisted, after(UNLISTING_MS))).toBeNull();
    expect(overwriteBlockOfW({ ...unlisted, unlistedAt: null }, T0)).toBeNull();
  });
});

describe("等待時間由呼叫端決定（SET_UNLIST_WAIT_SECONDS）", () => {
  it("應該照傳入的等待時間判斷：設很短（1 分鐘）時，下架滿了就是已下架、可以覆蓋", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0, deletedAt: null };
    expect(listingStateOf(set, after(MIN - 1), MIN)).toBe("unlisting");
    expect(minutesUntilOverwritable(set, after(MIN - 1), MIN)).toBe(1);
    expect(listingStateOf(set, after(MIN), MIN)).toBe("unlisted");
    expect(overwriteBlockOf(set, after(MIN), MIN)).toBeNull();
  });
});

describe("unlistingProgressOf", () => {
  it("應該在下架中帶已經過多久、總共要等多久，其他狀態回 null", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(unlistingProgressOf(set, after(20 * MIN), UNLISTING_MS)).toEqual({
      elapsedMs: 20 * MIN,
      waitMs: UNLISTING_MS,
    });
    expect(unlistingProgressOf(set, after(UNLISTING_MS), UNLISTING_MS)).toBeNull();
    expect(
      unlistingProgressOf({ access: "unlisted", unlistedAt: null }, T0, UNLISTING_MS),
    ).toBeNull();
    expect(
      unlistingProgressOf({ access: "public", unlistedAt: null }, T0, UNLISTING_MS),
    ).toBeNull();
  });
});
