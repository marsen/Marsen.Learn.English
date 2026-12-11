import { describe, expect, it } from "vitest";
import { bundleBlockOf } from "./bundleReady";

describe("打包成品能不能拿去上傳（#328）", () => {
  it("只有已打包、是最新的才可以", () => {
    expect(bundleBlockOf("fresh")).toBeNull();
  });

  it("要重新打包、還沒打包、只能組完整考卷的都不行，並說出原因", () => {
    expect(bundleBlockOf("stale")).toBe("stale");
    expect(bundleBlockOf("none")).toBe("none");
    expect(bundleBlockOf("exam_only")).toBe("exam_only");
  });

  it("出題資料夾找不到這一套，不行", () => {
    expect(bundleBlockOf(null)).toBe("missing");
  });
});
