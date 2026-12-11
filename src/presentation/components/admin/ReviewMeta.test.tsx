import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import { ReviewMeta } from "./ReviewMeta";

const render = (reviewedAt: Date | null) =>
  renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <ReviewMeta setId="s1" questionCount={10} reviewedAt={reviewedAt} />
    </NextIntlClientProvider>,
  );

describe("ReviewMeta 上次審稿時間", () => {
  it("伺服器畫面應該放骨架，不顯示時間", () => {
    const html = render(new Date("2026-10-23T06:05:00Z"));
    expect(html).toContain("上次審稿");
    expect(html).toContain("skeleton");
    expect(html).not.toContain("10/23");
  });

  it("沒審過就不顯示上次審稿", () => {
    expect(render(null)).not.toContain("上次審稿");
  });
});
