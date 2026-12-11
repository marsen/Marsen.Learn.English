import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";

describe("next.config 上傳上限", () => {
  it("proxy 和 Server Action 用同一個上傳上限（UPLOAD_BODY_LIMIT），不會只改到一邊", () => {
    const experimental = nextConfig.experimental ?? {};
    expect(experimental.proxyClientMaxBodySize).toBe(
      experimental.serverActions?.bodySizeLimit,
    );
  });
});
