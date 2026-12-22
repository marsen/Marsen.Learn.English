import { describe, expect, it } from "vitest";
import { isInviteCode } from "./inviteCode";

describe("邀請碼的格式", () => {
  it("應該收 12 字的 base64url", () => {
    expect(isInviteCode("abcDEF012_-z")).toBe(true);
  });

  it.each([
    "",
    "abcDEF012_-", // 11 字
    "abcDEF012_-zz", // 13 字
    "abcDEF012+/z",
    "abcDEF 12_-z",
    "abcDEF012_-z\n",
    "../../login1",
    "邀請碼邀請碼邀請碼邀請碼",
  ])("應該拒絕「%s」", (value) => {
    expect(isInviteCode(value)).toBe(false);
  });
});
