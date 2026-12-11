import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import {
  InfoTip,
  INFO_TIP_CLOSED,
  isInfoTipOpen,
  nextInfoTip,
  tipLeft,
  type InfoTipEvent,
} from "./InfoTip";

const run = (...events: InfoTipEvent[]) => events.reduce(nextInfoTip, INFO_TIP_CLOSED);

describe("InfoTip 開關", () => {
  it("應該一開始是收起的", () => {
    expect(isInfoTipOpen(INFO_TIP_CLOSED)).toBe(false);
  });

  it("手機：應該點一下打開、再點一下收起", () => {
    expect(isInfoTipOpen(run("click"))).toBe(true);
    expect(isInfoTipOpen(run("click", "click"))).toBe(false);
  });

  it("手機：應該點旁邊就收起", () => {
    expect(isInfoTipOpen(run("click", "dismiss"))).toBe(false);
  });

  it("電腦：應該滑鼠移上去打開、移開收起", () => {
    expect(isInfoTipOpen(run("hoverIn"))).toBe(true);
    expect(isInfoTipOpen(run("hoverIn", "hoverOut"))).toBe(false);
  });

  it("電腦：應該點一下後滑鼠移開也不收，再點一下才收", () => {
    expect(isInfoTipOpen(run("hoverIn", "click", "hoverOut"))).toBe(true);
    expect(isInfoTipOpen(run("hoverIn", "click", "click"))).toBe(false);
  });

  it("鍵盤：應該聚焦打開、焦點離開收起，Esc 也收起", () => {
    expect(isInfoTipOpen(run("focusIn"))).toBe(true);
    expect(isInfoTipOpen(run("focusIn", "focusOut"))).toBe(false);
    expect(isInfoTipOpen(run("focusIn", "dismiss"))).toBe(false);
  });
});

describe("InfoTip 位置", () => {
  it("應該在畫面夠寬時置中對齊 ⓘ", () => {
    // ⓘ 在 200～220，泡泡 100 寬 → 置中在 160；相對 ⓘ 外框是 -40
    expect(tipLeft({ left: 200, width: 20 }, 100, 1000)).toBe(-40);
  });

  it("應該在 ⓘ 靠左時不超出畫面左邊（留 8px）", () => {
    expect(tipLeft({ left: 20, width: 20 }, 200, 360)).toBe(8 - 20);
  });

  it("應該在 ⓘ 靠右時不超出畫面右邊（留 8px）", () => {
    expect(tipLeft({ left: 330, width: 20 }, 200, 360)).toBe(360 - 8 - 200 - 330);
  });
});

describe("InfoTip 無障礙", () => {
  const html = renderToString(<InfoTip label="說明">免費考卷的說明</InfoTip>);

  it("應該是一個有 aria-label 的按鈕，收起時 aria-expanded 為 false", () => {
    expect(html).toMatch(/<button type="button" aria-label="說明" aria-expanded="false"/);
  });

  it("應該用 aria-describedby 連到 role=tooltip 的說明文字（收起時也在頁面上讓報讀軟體讀）", () => {
    const describedBy = html.match(/aria-describedby="([^"]+)"/)?.[1];
    expect(describedBy).toBeTruthy();
    expect(html).toContain(`id="${describedBy}" role="tooltip"`);
    expect(html).toMatch(/role="tooltip"[^>]*>免費考卷的說明</);
  });

  it("應該讓 ⓘ 符號不被報讀（名稱用 aria-label）", () => {
    expect(html).toContain('<span aria-hidden="true">ⓘ</span>');
  });

  it("應該讓按鈕在手機至少 44px 見方，負邊距抵掉、字的位置不變", () => {
    const cls = html.match(/<button[^>]*class="([^"]*)"/)?.[1].split(" ") ?? [];
    expect(cls).toEqual(
      expect.arrayContaining(["max-md:h-11", "max-md:w-11", "max-md:-m-3"]),
    );
  });
});
