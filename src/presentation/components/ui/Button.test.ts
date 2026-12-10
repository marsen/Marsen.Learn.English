import { describe, it, expect } from "vitest";
import { buttonClass } from "./Button";

describe("buttonClass touch", () => {
  it("應該在 touch 時只對手機加最小高度 44px，電腦的尺寸不變", () => {
    const classes = buttonClass({ size: "sm", touch: true }).split(" ");
    expect(classes).toContain("max-md:min-h-11");
    expect(classes).toContain("py-1.5");
  });

  it("應該在沒給 touch 時不加最小高度", () => {
    expect(buttonClass({ size: "sm" })).not.toContain("min-h-11");
  });
});
