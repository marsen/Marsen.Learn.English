import { beforeEach, describe, expect, it } from "vitest";
import { InMemoryAccountRepository } from "@/infrastructure/persistence/inMemoryAccountRepository";
import { SignInByEmail } from "./signInByEmail";

let accounts: InMemoryAccountRepository;
const signIn = (email: string) => new SignInByEmail(accounts).execute(email);

beforeEach(() => {
  accounts = new InMemoryAccountRepository();
});

describe("SignInByEmail", () => {
  it("應該在沒有帳號時建立一個，角色是學生", async () => {
    const r = await signIn("new@example.com");
    const all = await accounts.list();
    expect(all).toHaveLength(1);
    expect(all[0].roles).toEqual(["student"]);
    expect(r).toEqual({ accountId: all[0].id, isNew: true });
  });

  it.each([[["admin"]], [["teacher"]], [["student"]], [[]]] as const)(
    "應該登入原帳號，角色 %j 不變、不多建帳號",
    async (roles) => {
      const a = await accounts.create("old@example.com");
      await accounts.setRoles(a.id, [...roles]);
      expect(await signIn("old@example.com")).toEqual({ accountId: a.id, isNew: false });
      const all = await accounts.list();
      expect(all).toHaveLength(1);
      expect(all[0].roles).toEqual(roles);
    },
  );

  it("應該在同一個新 email 同時登入兩次時只建一個帳號、只有一次算註冊", async () => {
    // 兩次都先看到「沒有帳號」，才各自去建立
    let waiting = 0;
    let release = () => {};
    const both = new Promise<void>((resolve) => (release = resolve));
    const find = accounts.findByEmail.bind(accounts);
    accounts.findByEmail = async (email) => {
      const found = await find(email);
      if (++waiting === 2) release();
      await both;
      return found;
    };
    const [a, b] = await Promise.all([signIn("n@example.com"), signIn("n@example.com")]);
    expect(a.accountId).toBe(b.accountId);
    expect([a.isNew, b.isNew].sort()).toEqual([false, true]);
    const all = await accounts.list();
    expect(all).toHaveLength(1);
    expect(all[0].roles).toEqual(["student"]);
  });
});
