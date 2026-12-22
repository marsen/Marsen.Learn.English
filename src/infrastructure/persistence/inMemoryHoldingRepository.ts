import type { HeldExam } from "@/domain/collection/accountHoldings";
import type { GrantPlan } from "@/domain/collection/grantRule";
import {
  GRANT_SOURCES,
  isHoldingSource,
  type GrantSource,
  type HoldingSource,
  type NewHolding,
} from "@/domain/collection/holding";
import type { GrantedHolding } from "@/domain/collection/newExams";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { isUnlockable } from "@/domain/collection/pool";
import type { ExamSet } from "@/domain/examSet/examSet";

type StoredHolding = NewHolding & { releasedAt: Date | null; notifiedAt: Date | null };

/** 可解鎖池要看的題組（記憶體版題組 repository 的 list 就符合） */
type SetSource = { list(): Promise<ExamSet[]> };

/**
 * 記憶體版擁有 repository（只給測試用）。照資料庫的兩個部分唯一索引擋重複：
 * 有效擁有（帳號、題組、範圍）、發放的冪等鍵（帳號、來源、source_ref）。
 * 發放要從可解鎖池挑，所以要給題組來源（沒給就當池子是空的）。
 */
export class InMemoryHoldingRepository implements HoldingRepository {
  private readonly holdings: StoredHolding[] = [];

  constructor(private readonly sets?: SetSource) {}

  async grant(holding: NewHolding): Promise<boolean> {
    const activeTaken = this.holdings.some(
      (h) =>
        h.releasedAt === null &&
        h.accountId === holding.accountId &&
        h.setId === holding.setId &&
        h.scope === holding.scope,
    );
    const refTaken =
      holding.sourceRef !== null &&
      this.holdings.some(
        (h) =>
          h.accountId === holding.accountId &&
          h.source === holding.source &&
          h.sourceRef === holding.sourceRef,
      );
    if (activeTaken || refTaken) return false;
    this.holdings.push({ ...holding, releasedAt: null, notifiedAt: null });
    return true;
  }

  async activeSetIds(accountId: string): Promise<Set<string>> {
    return new Set(
      this.holdings
        .filter((h) => h.accountId === accountId && h.scope === "full" && !h.releasedAt)
        .map((h) => h.setId),
    );
  }

  async activeSources(accountId: string): Promise<Map<string, HoldingSource>> {
    return new Map(
      this.holdings
        .filter(
          (h) =>
            h.accountId === accountId &&
            h.scope === "full" &&
            !h.releasedAt &&
            isHoldingSource(h.source),
        )
        .map((h) => [h.setId, h.source]),
    );
  }

  async grantRandom(plan: GrantPlan): Promise<string[]> {
    if (
      this.holdings.some(
        (h) => h.accountId === plan.accountId && plan.unlessHolds.includes(h.source),
      )
    )
      return [];
    const freeKeys: string[] = [];
    for (let k = 1; k <= plan.count; k++) {
      const ref = `${plan.eventKey}#${k}`;
      if (
        !this.holdings.some(
          (h) =>
            h.accountId === plan.accountId &&
            h.source === plan.source &&
            h.sourceRef === ref,
        )
      )
        freeKeys.push(ref);
    }
    const pool = shuffle(await this.unlockable(plan.accountId));
    const given: string[] = [];
    for (const [i, setId] of pool.slice(0, freeKeys.length).entries()) {
      const ok = await this.grant({
        accountId: plan.accountId,
        setId,
        scope: "full",
        source: plan.source,
        sourceRef: freeKeys[i],
        acquiredAt: plan.acquiredAt,
        maxUses: null,
      });
      if (ok) given.push(setId);
    }
    return given;
  }

  async findGrant(
    accountId: string,
    source: GrantSource,
    sourceRef: string,
  ): Promise<{ setId: string; acquiredAt: Date } | null> {
    const h = this.holdings.find(
      (x) =>
        x.accountId === accountId && x.source === source && x.sourceRef === sourceRef,
    );
    return h ? { setId: h.setId, acquiredAt: h.acquiredAt } : null;
  }

  async hasUnlockable(accountId: string): Promise<boolean> {
    return (await this.unlockable(accountId)).length > 0;
  }

  async activeGrants(accountId: string): Promise<GrantedHolding[]> {
    return this.holdings
      .filter(
        (h) =>
          h.accountId === accountId &&
          h.scope === "full" &&
          !h.releasedAt &&
          (GRANT_SOURCES as readonly string[]).includes(h.source),
      )
      .sort(
        (a, b) =>
          a.acquiredAt.getTime() - b.acquiredAt.getTime() ||
          (a.setId < b.setId ? -1 : a.setId > b.setId ? 1 : 0),
      )
      .map((h) => ({
        setId: h.setId,
        source: h.source as GrantSource,
        notifiedAt: h.notifiedAt,
      }));
  }

  async markNotified(
    accountId: string,
    setIds: readonly string[],
    at: Date,
  ): Promise<void> {
    for (const h of this.holdings)
      if (h.accountId === accountId && setIds.includes(h.setId) && !h.notifiedAt)
        h.notifiedAt = at;
  }

  async listActive(): Promise<HeldExam[]> {
    const titles = new Map(
      (this.sets ? await this.sets.list() : []).map((s) => [s.setId, s.title]),
    );
    return this.holdings
      .filter((h) => h.scope === "full" && !h.releasedAt)
      .sort(
        (a, b) =>
          a.acquiredAt.getTime() - b.acquiredAt.getTime() ||
          (a.setId < b.setId ? -1 : a.setId > b.setId ? 1 : 0),
      )
      .map((h) => ({
        accountId: h.accountId,
        setId: h.setId,
        title: titles.get(h.setId) ?? null,
        source: h.source,
        acquiredAt: h.acquiredAt,
      }));
  }

  /** 可解鎖池：池子條件成立、這個帳號還沒有效擁有的題組編號 */
  private async unlockable(accountId: string): Promise<string[]> {
    const owned = await this.activeSetIds(accountId);
    const all = this.sets ? await this.sets.list() : [];
    return all.filter((s) => isUnlockable(s) && !owned.has(s.setId)).map((s) => s.setId);
  }

  /** 測試用：放掉某帳號在某題組、範圍的有效擁有（資料庫之後用 released_at） */
  release(accountId: string, setId: string, scope: NewHolding["scope"], at: Date): void {
    for (const h of this.holdings)
      if (
        h.releasedAt === null &&
        h.accountId === accountId &&
        h.setId === setId &&
        h.scope === scope
      )
        h.releasedAt = at;
  }

  /** 測試用：全部的擁有（含已放掉的） */
  all(): StoredHolding[] {
    return this.holdings.map((h) => ({ ...h }));
  }
}

function shuffle<T>(xs: T[]): T[] {
  const out = [...xs];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}
