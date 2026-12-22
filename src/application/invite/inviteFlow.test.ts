import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { isInviteCode } from "@/domain/invite/inviteCode";
import type { InviteRepository } from "@/domain/invite/inviteRepository";
import { CryptoSecretTokens } from "@/infrastructure/auth/cryptoSecretTokens";
import { InMemoryAccountRepository } from "@/infrastructure/persistence/inMemoryAccountRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GetMyInviteCode } from "./getMyInviteCode";
import { RecordInvitation } from "./recordInvitation";
import { ResolveInvite } from "./resolveInvite";

let accounts: InMemoryAccountRepository;
let invites: InMemoryInviteRepository;
let myCode: GetMyInviteCode;
let resolve: ResolveInvite;
let record: RecordInvitation;

async function account(email: string, roles: Role[] = ["student"]): Promise<Account> {
  const { id } = await accounts.create(email);
  await accounts.setRoles(id, roles);
  return (await accounts.findById(id))!;
}

beforeEach(() => {
  accounts = new InMemoryAccountRepository();
  invites = new InMemoryInviteRepository();
  myCode = new GetMyInviteCode(invites, new CryptoSecretTokens());
  resolve = new ResolveInvite(invites, accounts);
  record = new RecordInvitation(resolve, invites);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("GetMyInviteCode：自己的邀請碼", () => {
  it("應該給學生 12 字的碼，再看都是同一個，跟 email 無關", async () => {
    const a = await account("inviter@x.test");
    const code = await myCode.execute({ actor: a });
    expect(isInviteCode(code!)).toBe(true);
    expect(await myCode.execute({ actor: a })).toBe(code);
    const b = await account("other@x.test");
    expect(await myCode.execute({ actor: b })).not.toBe(code);
  });

  it("應該在同時開兩個分頁時拿到同一個", async () => {
    const actor = await account("inviter@x.test");
    const codes = await Promise.all([
      myCode.execute({ actor }),
      myCode.execute({ actor }),
    ]);
    expect(codes[0]).not.toBeNull();
    expect(codes[1]).toBe(codes[0]);
  });

  it("應該給兼老師、管理員的學生", async () => {
    const actor = await account("all@x.test", ["admin", "teacher", "student"]);
    expect(await myCode.execute({ actor })).not.toBeNull();
  });

  it("應該不給路人、純老師、純管理員，也不產生碼", async () => {
    const create = vi.spyOn(invites, "createCode");
    expect(await myCode.execute({ actor: null })).toBeNull();
    for (const roles of [["teacher"], ["admin"], ["admin", "teacher"], []] as Role[][])
      expect(
        await myCode.execute({ actor: await account(`${roles.join()}@x.test`, roles) }),
      ).toBeNull();
    expect(create).not.toHaveBeenCalled();
  });
});

describe("ResolveInvite：碼有沒有效", () => {
  it("應該查得到碼的主人", async () => {
    const actor = await account("inviter@x.test");
    const code = await myCode.execute({ actor });
    expect(await resolve.execute(code)).toEqual({ inviterId: actor.id });
  });

  it("應該對沒有碼、格式錯、查不到、已撤銷都回 null", async () => {
    const code = await myCode.execute({ actor: await account("inviter@x.test") });
    for (const bad of [null, "", "short", "../../login1", "zzzzzzzzzzzz"])
      expect(await resolve.execute(bad)).toBeNull();
    invites.revoke(code!, new Date());
    expect(await resolve.execute(code)).toBeNull();
  });

  it("應該在格式錯時不查資料庫", async () => {
    const lookup = vi.spyOn(invites, "ownerOfActiveCode");
    for (const bad of ["", "short", "../../login1"]) await resolve.execute(bad);
    expect(lookup).not.toHaveBeenCalled();
  });

  it("應該告訴登入頁有效或無效；查碼出錯回 unknown，log 有原因、沒有碼", async () => {
    const code = (await myCode.execute({ actor: await account("inviter@x.test") }))!;
    expect(await resolve.forDisplay(code)).toBe("valid");
    expect(await resolve.forDisplay("zzzzzzzzzzzz")).toBe("invalid");
    expect(await resolve.forDisplay(null)).toBe("invalid");

    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    const failure = new Error(`Failed query: select …\nparams: ${code}`, {
      cause: new Error("connection reset"),
    });
    vi.spyOn(invites, "ownerOfActiveCode").mockRejectedValue(failure);
    expect(await resolve.forDisplay(code)).toBe("unknown");
    const line = log.mock.calls.flat().join(" ");
    expect(line).toContain("connection reset");
    expect(line).not.toContain(code);
    // 記邀請靠 execute 往外丟，自己隔離
    await expect(resolve.execute(code)).rejects.toThrow(failure);
  });

  it("應該在主人不再是學生時無效，恢復後又有效", async () => {
    const actor = await account("inviter@x.test");
    const code = await myCode.execute({ actor });
    await accounts.setRoles(actor.id, ["teacher"]);
    expect(await resolve.execute(code)).toBeNull();
    await accounts.setRoles(actor.id, ["student"]);
    expect(await resolve.execute(code)).not.toBeNull();
  });
});

describe("RecordInvitation：登入成功後記邀請", () => {
  let inviter: Account;
  let friend: Account;
  let code: string;
  beforeEach(async () => {
    inviter = await account("inviter@x.test");
    friend = await account("friend@x.test");
    code = (await myCode.execute({ actor: inviter }))!;
  });

  it("應該在新帳號帶著有效的碼時記一筆", async () => {
    await record.execute({ accountId: friend.id, isNew: true, code });
    expect(invites.all()).toEqual([
      { inviteeId: friend.id, inviterId: inviter.id, code, at: expect.any(Date) },
    ]);
  });

  it("應該不記已有帳號的人、沒有碼的人", async () => {
    await record.execute({ accountId: friend.id, isNew: false, code });
    await record.execute({ accountId: friend.id, isNew: true, code: null });
    expect(invites.all()).toEqual([]);
  });

  it("應該在記的當下重查：碼無效、剛被撤銷就不記", async () => {
    await record.execute({ accountId: friend.id, isNew: true, code: "zzzzzzzzzzzz" });
    invites.revoke(code, new Date());
    await record.execute({ accountId: friend.id, isNew: true, code });
    expect(invites.all()).toEqual([]);
  });

  it("應該不記自己邀自己", async () => {
    await record.execute({ accountId: inviter.id, isNew: true, code });
    expect(invites.all()).toEqual([]);
  });

  it("應該在資料庫出錯時不往外丟，log 有帳號 id 和原因、沒有碼", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    // Drizzle 的錯誤長這樣：外層附查詢和參數，真正的原因在 cause
    const failing = (error: Error): Pick<InviteRepository, "recordInvitation"> => ({
      recordInvitation: () => Promise.reject(error),
    });
    const wrapped = new Error(`Failed query: insert …\nparams: ${friend.id},${code}`, {
      cause: new Error("connection reset"),
    });
    for (const [error, reason] of [
      [wrapped, "connection reset"],
      [new Error(`bad value ${code}`), "bad value [code]"],
    ] as const) {
      log.mockClear();
      const r = new RecordInvitation(resolve, failing(error));
      await expect(
        r.execute({ accountId: friend.id, isNew: true, code }),
      ).resolves.toBeUndefined();
      expect(log).toHaveBeenCalledTimes(1);
      const line = log.mock.calls[0].join(" ");
      expect(line).toContain(friend.id);
      expect(line).toContain(reason);
      expect(line).not.toContain(code);
      expect(line).not.toContain("@");
    }
  });

  it("應該在查碼出錯時也不往外丟", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(invites, "ownerOfActiveCode").mockRejectedValue(new Error("down"));
    await expect(
      record.execute({ accountId: friend.id, isNew: true, code }),
    ).resolves.toBeUndefined();
    expect(invites.all()).toEqual([]);
  });
});
