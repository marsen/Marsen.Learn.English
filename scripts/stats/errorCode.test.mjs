import { describe, expect, it } from "vitest";
import { errorCode } from "./errorCode.mts";

describe("只取錯誤代碼（#402）", () => {
  it("應該從包起來的錯誤裡找到代碼", () => {
    const pg = Object.assign(new Error("secret"), { code: "42P01" });
    expect(errorCode(new Error("Failed query: secret", { cause: pg }))).toBe("42P01");
  });

  it("應該找得到 Neon 放在 sourceError 裡的連線錯誤", () => {
    const dns = Object.assign(new Error("host"), { code: "ENOTFOUND" });
    const neon = Object.assign(new Error("connect"), {
      sourceError: new TypeError("fetch failed", { cause: dns }),
    });
    expect(errorCode(new Error("Failed query", { cause: neon }))).toBe("ENOTFOUND");
  });

  it("找不到、或 code 不像代碼時回 UNKNOWN，不帶出內容", () => {
    expect(errorCode(new Error("postgresql://secret"))).toBe("UNKNOWN");
    expect(errorCode({ code: "postgresql://secret" })).toBe("UNKNOWN");
    expect(errorCode("secret")).toBe("UNKNOWN");
    expect(errorCode(null)).toBe("UNKNOWN");
  });
});
