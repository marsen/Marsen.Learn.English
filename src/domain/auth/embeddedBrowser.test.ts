import { describe, expect, it } from "vitest";
import { isEmbeddedBrowser } from "./embeddedBrowser";

const IPHONE =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15";
const ANDROID =
  "Mozilla/5.0 (Linux; Android 15; Pixel 9; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36";

describe("isEmbeddedBrowser", () => {
  it.each([
    ["LINE iOS", `${IPHONE} (KHTML, like Gecko) Mobile/15E148 Safari Line/14.19.0`],
    ["LINE Android", `${ANDROID} Line/14.19.0/IAB`],
    ["Facebook iOS", `${IPHONE} Mobile/15E148 [FBAN/FBIOS;FBAV/490.0.0.0;FBDV/iPhone]`],
    ["Facebook Android", `${ANDROID} [FB_IAB/FB4A;FBAV/490.0.0.0;]`],
    ["Instagram", `${IPHONE} Mobile/15E148 Instagram 360.0.0.0 (iPhone16,1; iOS 18_1)`],
  ])("應該認得 %s 的內建瀏覽器", (_name, ua) => {
    expect(isEmbeddedBrowser(ua)).toBe(true);
  });

  it.each([
    [
      "iOS Safari",
      `${IPHONE} (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1`,
    ],
    [
      "Android Chrome",
      "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    ],
    ["名字剛好有 line 的", `${IPHONE} Offline/1.0 Online/2.0`],
    ["沒有 User-Agent", null],
  ])("應該把 %s 當一般瀏覽器", (_name, ua) => {
    expect(isEmbeddedBrowser(ua)).toBe(false);
  });
});
