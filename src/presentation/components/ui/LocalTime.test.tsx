import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { LocalTime } from "./LocalTime";

describe("LocalTime 伺服器畫面", () => {
  it("不應該顯示時間（伺服器不猜時區），只放閃光骨架", () => {
    const html = renderToString(<LocalTime value={new Date("2026-10-23T06:05:00Z")} />);
    expect(html).toContain("skeleton");
    expect(html).toContain('aria-hidden="true"');
    expect(html).not.toContain("<time");
    expect(html).not.toMatch(/\d\d\/\d\d|\d\d:\d\d/);
  });

  it("骨架寬度應該跟文字差不多：日期時間比只有日期寬", () => {
    expect(renderToString(<LocalTime value="2026-10-23T06:05:00Z" />)).toContain(
      "w-[11ch]",
    );
    expect(
      renderToString(<LocalTime value="2026-10-23T06:05:00Z" format="day" />),
    ).toContain("w-[5ch]");
  });
});
