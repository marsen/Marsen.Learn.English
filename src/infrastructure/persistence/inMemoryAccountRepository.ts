import { randomUUID } from "node:crypto";
import type { Account } from "@/domain/account/account";
import type { AccountRepository } from "@/domain/account/accountRepository";
import type { Role } from "@/domain/account/role";

/** 記憶體版帳號 repository（只給測試用；網站本身一律用資料庫）。 */
export class InMemoryAccountRepository implements AccountRepository {
  constructor(private readonly accounts: Account[] = []) {}

  async findById(id: string): Promise<Account | null> {
    return this.copy(this.accounts.find((a) => a.id === id));
  }

  async findByEmail(email: string): Promise<Account | null> {
    return this.copy(this.accounts.find((a) => a.email === email));
  }

  async create(email: string): Promise<Account> {
    const account: Account = {
      id: randomUUID(),
      email,
      roles: [],
      createdAt: new Date(),
    };
    this.accounts.push(account);
    return { ...account, roles: [] };
  }

  async createIfAbsent(email: string): Promise<{ account: Account; created: boolean }> {
    // 檢查和建立之間不能有 await，才跟資料庫的 ON CONFLICT 一樣不會重複建立
    const existing = this.copy(this.accounts.find((a) => a.email === email));
    if (existing) return { account: existing, created: false };
    return { account: await this.create(email), created: true };
  }

  async addRole(accountId: string, role: Role): Promise<void> {
    const account = this.accounts.find((a) => a.id === accountId);
    if (account && !account.roles.includes(role)) account.roles.push(role);
  }

  async setRoles(accountId: string, roles: Role[]): Promise<void> {
    const account = this.accounts.find((a) => a.id === accountId);
    if (account) account.roles = [...roles];
  }

  async list(): Promise<Account[]> {
    return [...this.accounts]
      .sort((a, b) => a.email.localeCompare(b.email))
      .map((a) => ({ ...a, roles: [...a.roles] }));
  }

  private copy(account: Account | undefined): Account | null {
    return account ? { ...account, roles: [...account.roles] } : null;
  }
}
