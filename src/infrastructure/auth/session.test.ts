import { describe, it, expect } from "vitest";
import { createSessionToken, verifySessionToken } from "./session";

describe("session", () => {
  it("應該能驗證自己簽出的 token，並取回帳號 id", async () => {
    const token = await createSessionToken("account-1");
    expect(await verifySessionToken(token)).toEqual({ sub: "account-1" });
  });

  it("應該拒絕被竄改的 token", async () => {
    const token = await createSessionToken("account-1");
    // 改簽章的第一個字（6 個位元都算數）。不能改最後一個字：base64url 最後一個字有 2 個位元不用，
    // 原本「最後兩字換成 xx」大約每 1000 次有 1 次解出來的簽章一樣，測試就偶爾失敗
    const dot = token.lastIndexOf(".") + 1;
    const tampered =
      token.slice(0, dot) + (token[dot] === "A" ? "B" : "A") + token.slice(dot + 1);
    expect(await verifySessionToken(tampered)).toBeNull();
  });

  it("應該拒絕竄改內容（帳號 id）的 token", async () => {
    const token = await createSessionToken("account-1");
    const [header, , signature] = token.split(".");
    const other = Buffer.from(JSON.stringify({ sub: "account-2" })).toString("base64url");
    expect(await verifySessionToken(`${header}.${other}.${signature}`)).toBeNull();
  });
});
