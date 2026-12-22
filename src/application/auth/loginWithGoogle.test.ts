import { beforeEach, describe, expect, it } from "vitest";
import { InMemoryAccountRepository } from "@/infrastructure/persistence/inMemoryAccountRepository";
import { LoginWithGoogle } from "./loginWithGoogle";
import type { GoogleIdentityProvider } from "./ports";
import { SignInByEmail } from "./signInByEmail";

type Identity = Awaited<ReturnType<GoogleIdentityProvider["exchange"]>>;

let accounts: InMemoryAccountRepository;
beforeEach(() => {
  accounts = new InMemoryAccountRepository();
});

const input = { code: "c", codeVerifier: "v", nonce: "n" };
function login(identity: Identity) {
  const google: GoogleIdentityProvider = {
    authorizationUrl: () => "",
    exchange: async (i) => {
      expect(i).toEqual(input);
      return identity;
    },
  };
  return new LoginWithGoogle(google, new SignInByEmail(accounts)).execute(input);
}
const verified = (email: string): Identity => ({ ok: true, email, emailVerified: true });

describe("LoginWithGoogle", () => {
  it("應該替沒用過的 email 建立學生帳號（註冊）", async () => {
    const r = await login(verified("New@Example.com"));
    const account = await accounts.findByEmail("new@example.com");
    expect(account?.roles).toEqual(["student"]);
    expect(r).toEqual({ ok: true, accountId: account?.id, isNew: true, guestId: null });
  });

  it("應該登入同 email 的既有帳號（大小寫不同也算），角色不變", async () => {
    const a = await accounts.create("admin@marsen.me");
    await accounts.addRole(a.id, "admin");
    expect(await login(verified("Admin@Marsen.me"))).toEqual({
      ok: true,
      accountId: a.id,
      isNew: false,
      guestId: null,
    });
    expect((await accounts.list()).map((x) => x.roles)).toEqual([["admin"]]);
  });

  it("應該不去掉 Gmail 的點和 +（跟登入碼一樣，當成不同的 email）", async () => {
    await accounts.create("ab@gmail.com");
    const r = await login(verified("a.b+x@gmail.com"));
    expect(r.ok && r.isNew).toBe(true);
    expect(await accounts.findByEmail("a.b+x@gmail.com")).not.toBeNull();
  });

  it("應該不把長得像的字（U+212A）當成英文字母，登入到別人的帳號", async () => {
    const a = await accounts.create("mark@gmail.com");
    expect(await login(verified("mar\u212A@gmail.com"))).toEqual({
      ok: false,
      error: { code: "googleFailed" },
    });
    expect(await accounts.list()).toHaveLength(1);
    // 對照：一般的大小寫不同照樣登入
    const r = await login(verified("Mark@Gmail.com"));
    expect(r.ok && r.accountId).toBe(a.id);
    expect(await accounts.list()).toHaveLength(1);
  });

  it("應該在 email 沒驗證時不登入、不建帳號，就算已經有這個帳號", async () => {
    await accounts.create("old@example.com");
    for (const email of ["old@example.com", "new@example.com"])
      expect(await login({ ok: true, email, emailVerified: false })).toEqual({
        ok: false,
        error: { code: "googleEmailUnverified" },
      });
    expect(await accounts.list()).toHaveLength(1);
  });

  it("應該在跟 Google 換資料失敗、email 格式不對時算沒有完成", async () => {
    for (const identity of [{ ok: false } as const, verified("not-an-email")])
      expect(await login(identity)).toEqual({
        ok: false,
        error: { code: "googleFailed" },
      });
    expect(await accounts.list()).toHaveLength(0);
  });
});
