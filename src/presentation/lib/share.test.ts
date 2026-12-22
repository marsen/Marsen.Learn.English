import { describe, expect, it, vi } from "vitest";
import { shareWith } from "./share";

const data = { text: "一起練", url: "https://x.test/invite/abc" };

describe("shareWith：系統分享", () => {
  it("應該把文字和網址交給系統", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    await shareWith({ share }, data);
    expect(share).toHaveBeenCalledWith(data);
  });

  it("應該不把使用者取消當錯誤", async () => {
    const share = vi.fn().mockRejectedValue(new DOMException("cancelled", "AbortError"));
    await expect(shareWith({ share }, data)).resolves.toBeUndefined();
  });

  it("應該把其他錯誤丟出去", async () => {
    const share = vi.fn().mockRejectedValue(new DOMException("no", "NotAllowedError"));
    await expect(shareWith({ share }, data)).rejects.toThrow("no");
  });
});
