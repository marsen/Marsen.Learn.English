import { describe, it, expect } from "vitest";
import { choiceOptionTone } from "./resultCard";

describe("choiceOptionTone", () => {
  it("路人答對（沒有正解）：自己選的是綠，不是紅", () => {
    expect(choiceOptionTone(true, false, true)).toBe("correct");
  });
  it("答錯：自己選的是紅，正解是綠", () => {
    expect(choiceOptionTone(true, false, false)).toBe("wrong");
    expect(choiceOptionTone(false, true, false)).toBe("correct");
  });
  it("會員答對：自己選的就是正解，綠", () => {
    expect(choiceOptionTone(true, true, true)).toBe("correct");
  });
  it("沒選、也不是正解的選項不上色", () => {
    expect(choiceOptionTone(false, false, false)).toBeNull();
  });
});
