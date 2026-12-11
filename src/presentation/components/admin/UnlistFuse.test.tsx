import { describe, expect, it } from "vitest";
import { renderToString } from "react-dom/server";
import { UnlistFuse, fusePercent } from "./UnlistFuse";

describe("fusePercent", () => {
  it("應該照已經過的時間算出燒掉幾 %，超出範圍夾在 0–100", () => {
    expect(fusePercent({ elapsedMs: 0, waitMs: 5000 })).toBe(0);
    expect(fusePercent({ elapsedMs: 2500, waitMs: 5000 })).toBe(50);
    expect(fusePercent({ elapsedMs: 9000, waitMs: 5000 })).toBe(100);
    expect(fusePercent({ elapsedMs: -1, waitMs: 5000 })).toBe(0);
  });
});

describe("UnlistFuse", () => {
  it("應該在下架中時用淡藍底、灰色從目前進度開始，按鈕拿到 fusing=true", () => {
    const html = renderToString(
      <UnlistFuse progress={{ elapsedMs: 1000, waitMs: 4000 }} idleClassName="bg-muted">
        {(fusing) => (fusing ? "下架中" : "下架")}
      </UnlistFuse>,
    );
    expect(html).toContain("bg-info-soft");
    expect(html).toContain("width:25%");
    expect(html).toContain("下架中");
  });

  it("應該在不是下架中時不燒，底色照 idleClassName", () => {
    const html = renderToString(
      <UnlistFuse progress={null} idleClassName="bg-muted">
        {(fusing) => (fusing ? "下架中" : "下架")}
      </UnlistFuse>,
    );
    expect(html).toContain("bg-muted");
    expect(html).not.toContain("bg-info-soft");
    expect(html).toContain("下架");
    expect(html).not.toContain("下架中");
  });
});
