import { PGlite } from "@electric-sql/pglite";
import { drizzle } from "drizzle-orm/pglite";
import { migrate } from "drizzle-orm/pglite/migrator";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { AccountRepository } from "@/domain/account/accountRepository";
import type { Db } from "@/infrastructure/db/client";
import * as schema from "@/infrastructure/db/schema";
import { DrizzleAccountRepository } from "./drizzleAccountRepository";
import { InMemoryAccountRepository } from "./inMemoryAccountRepository";

/** createIfAbsent（#386）：資料庫版在記憶體裡的 PostgreSQL（PGlite）跑真的 SQL，兩個版本要一致 */
let pg: PGlite;
let drizzleRepo: DrizzleAccountRepository;

beforeAll(async () => {
  pg = new PGlite();
  const db = drizzle(pg, { schema });
  await migrate(db, { migrationsFolder: "drizzle" });
  drizzleRepo = new DrizzleAccountRepository(db as unknown as Db);
}, 60_000);

afterAll(async () => {
  await pg.close();
});

const versions: [string, () => AccountRepository][] = [
  ["資料庫版（PGlite）", () => drizzleRepo],
  ["記憶體版", () => new InMemoryAccountRepository()],
];

describe.each(versions)("createIfAbsent：%s", (_name, make) => {
  it("應該在沒有這個 email 時建立，之後回同一個帳號和原本的角色", async () => {
    const repo = make();
    const first = await repo.createIfAbsent("one@x.test");
    expect(first).toMatchObject({
      created: true,
      account: { email: "one@x.test", roles: [] },
    });
    await repo.addRole(first.account.id, "teacher");
    expect(await repo.createIfAbsent("one@x.test")).toEqual({
      created: false,
      account: { ...first.account, roles: ["teacher"] },
    });
  });

  it("應該在同時建立時只有一個 created", async () => {
    const repo = make();
    const results = await Promise.all([
      repo.createIfAbsent("two@x.test"),
      repo.createIfAbsent("two@x.test"),
    ]);
    expect(results.map((r) => r.created).sort()).toEqual([false, true]);
    expect(results[0].account.id).toBe(results[1].account.id);
  });
});
