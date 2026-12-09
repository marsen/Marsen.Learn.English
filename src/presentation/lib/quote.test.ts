import { describe, it, expect } from "vitest";
import { splitQuote } from "./quote";

describe("splitQuote", () => {
  it("把整句切成引文前、引文、引文後", () => {
    expect(
      splitQuote("I live at 37 Maple Court, near the park.", "37 Maple Court"),
    ).toEqual({
      before: "I live at ",
      match: "37 Maple Court",
      after: ", near the park.",
    });
  });

  it("不分大小寫，標亮的是原句的寫法", () => {
    expect(splitQuote("Maple Court it is.", "maple court")?.match).toBe("Maple Court");
  });

  it("找不到或引文是空的就回 null", () => {
    expect(splitQuote("Hello.", "goodbye")).toBeNull();
    expect(splitQuote("Hello.", "  ")).toBeNull();
  });
});
