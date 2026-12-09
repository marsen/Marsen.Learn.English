import { describe, it, expect } from "vitest";
import { scrollDelta } from "./keepInView";

// 可見範圍：頂端狀態列下緣 60，鍵盤上緣 400
const view = { top: 60, bottom: 400 };

describe("scrollDelta", () => {
  it("輸入框整個在可見範圍裡（含留白）就不捲", () => {
    expect(scrollDelta({ top: 100, bottom: 130 }, view)).toBe(0);
  });

  it("被鍵盤擋住：往下捲，讓輸入框到可見範圍中間", () => {
    // 輸入框中心 515，可見範圍中心 230
    expect(scrollDelta({ top: 500, bottom: 530 }, view)).toBe(285);
  });

  it("被頂端狀態列蓋住：往上捲到中間", () => {
    // 輸入框中心 55，可見範圍中心 230
    expect(scrollDelta({ top: 40, bottom: 70 }, view)).toBe(-175);
  });

  it("太貼邊（離鍵盤不到 16px）也要捲", () => {
    expect(scrollDelta({ top: 360, bottom: 390 }, view)).not.toBe(0);
  });

  it("輸入框比可見範圍還高：對齊上緣", () => {
    expect(scrollDelta({ top: 500, bottom: 900 }, view)).toBe(500 - 60 - 16);
  });
});
