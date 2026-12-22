import type { HeldExam } from "./accountHoldings";
import type { GrantPlan } from "./grantRule";
import type { GrantSource, HoldingSource, NewHolding } from "./holding";
import type { GrantedHolding } from "./newExams";

/** 擁有的儲存 port。不提供刪除：放掉只記時間。 */
export interface HoldingRepository {
  /**
   * 給一筆擁有。同一個帳號、題組、範圍已有有效的一筆就不寫；
   * 真的寫進去回 true，已經有了回 false。同時寫入也只會有一筆。
   */
  grant(holding: NewHolding): Promise<boolean>;

  /** 這個帳號有效擁有（整份、還沒放掉）的題組編號 */
  activeSetIds(accountId: string): Promise<Set<string>>;

  /**
   * 這個帳號有效擁有（整份、還沒放掉）的題組各是怎麼來的（#385，只拿來顯示；能不能考看 activeSetIds）。
   * 不認得的來源不列
   */
  activeSources(accountId: string): Promise<Map<string, HoldingSource>>;

  /**
   * 照發放規則從可解鎖池（collection/pool.ts）隨機挑、寫入，回傳實際寫進去的題組編號。
   * - 冪等：同一個 source、`${eventKey}#k` 已經給過的 k 不重給（補到 count 份）；同時跑兩次也不會多給
   * - 帳號有 unlessHolds 裡的來源（含已放掉的）就什麼都不寫
   * - 池子不夠就給能給的，沒用到的 k 留給下次
   */
  grantRandom(plan: GrantPlan): Promise<string[]>;

  /**
   * 照冪等鍵找某次發放寫進去的那一筆（含已放掉的）；沒寫過回 null（#381 成績頁判斷這次有沒有送）
   */
  findGrant(
    accountId: string,
    source: GrantSource,
    sourceRef: string,
  ): Promise<{ setId: string; acquiredAt: Date } | null>;

  /** 可解鎖池裡還有沒有這個帳號沒擁有的考卷 */
  hasUnlockable(accountId: string): Promise<boolean>;

  /** 發放規則送的（signup、weekly、perfect）有效擁有，附來源、通知看過了沒（#370 新考卷通知） */
  activeGrants(accountId: string): Promise<GrantedHolding[]>;

  /** 記下這個帳號看過這幾份的新考卷通知（只改自己的、還沒記過的；重複呼叫無害） */
  markNotified(accountId: string, setIds: readonly string[], at: Date): Promise<void>;

  /** 所有帳號有效擁有（整份、還沒放掉）的考卷，附標題（#376 管理員看帳號用） */
  listActive(): Promise<HeldExam[]>;
}
