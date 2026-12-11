import { describe, expect, it } from "vitest";
import {
  UNLISTING_MS,
  listingStateOf,
  minutesUntilOverwritable,
  overwriteBlockOf,
  unlistedAtAfter,
} from "./listing";

const T0 = new Date("2026-12-11T10:00:00Z");
const after = (ms: number) => new Date(T0.getTime() + ms);
const MIN = 60_000;

describe("listingStateOf", () => {
  it("應該把公開、會員都當成上架，不管下架時間", () => {
    expect(listingStateOf({ access: "public", unlistedAt: null }, T0)).toBe("listed");
    expect(listingStateOf({ access: "members", unlistedAt: T0 }, T0)).toBe("listed");
  });

  it("應該在下架未滿 1 小時時是下架中", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(listingStateOf(set, T0)).toBe("unlisting");
    expect(listingStateOf(set, after(UNLISTING_MS - 1))).toBe("unlisting");
  });

  it("應該在下架剛好滿 1 小時起是已下架", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(listingStateOf(set, after(UNLISTING_MS))).toBe("unlisted");
    expect(listingStateOf(set, after(UNLISTING_MS * 5))).toBe("unlisted");
  });

  it("應該把沒記到下架時間的下架題組（新上傳、#364 之前下架的）當成已下架", () => {
    expect(listingStateOf({ access: "unlisted", unlistedAt: null }, T0)).toBe("unlisted");
  });
});

describe("minutesUntilOverwritable", () => {
  it("應該算出下架中還要幾分鐘，無條件進位", () => {
    const set = { access: "unlisted" as const, unlistedAt: T0 };
    expect(minutesUntilOverwritable(set, T0)).toBe(60);
    expect(minutesUntilOverwritable(set, after(30 * MIN + 1))).toBe(30);
    expect(minutesUntilOverwritable(set, after(UNLISTING_MS - 1))).toBe(1);
  });

  it("應該在不是下架中時回 null", () => {
    expect(
      minutesUntilOverwritable(
        { access: "unlisted", unlistedAt: T0 },
        after(UNLISTING_MS),
      ),
    ).toBeNull();
    expect(
      minutesUntilOverwritable({ access: "members", unlistedAt: null }, T0),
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
      overwriteBlockOf({ ...unlisted, deletedAt: T0 }, after(UNLISTING_MS * 10)),
    ).toBe("setDeleted");
  });

  it("應該擋下上架中、下架中的", () => {
    expect(overwriteBlockOf({ ...unlisted, access: "members" }, T0)).toBe("setListed");
    expect(overwriteBlockOf({ ...unlisted, access: "public" }, T0)).toBe("setListed");
    expect(overwriteBlockOf(unlisted, after(UNLISTING_MS - 1))).toBe("setUnlisting");
  });

  it("應該讓已下架的可以覆蓋", () => {
    expect(overwriteBlockOf(unlisted, after(UNLISTING_MS))).toBeNull();
    expect(overwriteBlockOf({ ...unlisted, unlistedAt: null }, T0)).toBeNull();
  });
});
