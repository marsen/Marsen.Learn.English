import { describe, expect, it } from "vitest";
import { closableBefore, guestAttemptCutoff, loginTokenCutoff } from "./monthlyStats";

const at = (iso: string) => new Date(iso);

describe("保存期限（#402）", () => {
  it("登入碼紀錄保存 180 天", () => {
    expect(loginTokenCutoff(at("2026-12-24T01:02:03Z"))).toEqual(
      at("2026-06-27T01:02:03Z"),
    );
  });

  it("路人作答保存 2 個日曆年（中間有閏年也一樣）", () => {
    expect(guestAttemptCutoff(at("2026-12-24T01:02:03Z"))).toEqual(
      at("2024-12-24T01:02:03Z"),
    );
    expect(guestAttemptCutoff(at("2029-01-10T00:00:00Z"))).toEqual(
      at("2027-01-10T00:00:00Z"),
    );
  });

  it("2 月 29 日往前推應該是 2 月 28 日，不會提早刪 3 月 1 日的", () => {
    expect(guestAttemptCutoff(at("2028-02-29T05:00:00Z"))).toEqual(
      at("2026-02-28T05:00:00Z"),
    );
  });

  it("月底過後滿 7 天才能月結", () => {
    expect(closableBefore(at("2027-01-07T16:00:00Z"))).toEqual(
      at("2026-12-31T16:00:00Z"),
    );
  });
});
