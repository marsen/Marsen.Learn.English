import type { NewHolding } from "./holding";

/** 擁有的儲存 port。不提供刪除：放掉只記時間。 */
export interface HoldingRepository {
  /**
   * 給一筆擁有。同一個帳號、題組、範圍已有有效的一筆就不寫；
   * 真的寫進去回 true，已經有了回 false。同時寫入也只會有一筆。
   */
  grant(holding: NewHolding): Promise<boolean>;
}
