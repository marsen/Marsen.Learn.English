import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";

export type DeleteExamSetsResult =
  { ok: true; deleted: number } | { ok: false; problem: string };

/**
 * 刪掉題組（管理員）：任何狀態、有沒有人寫過都能刪。
 * 刪除＝刪除標記（#345）：從清單消失、不能再開始考；資料列、答案卡、錄音檔都留著，
 * 已開始的作答照樣考得完、交得了卷、看得到成績。真正清掉的時機見 #342。
 * 作答紀錄、審稿紀錄保留。不存在（或已刪除）的 setId 略過。
 */
export class DeleteExamSets {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    actor: Account;
    setIds: string[];
  }): Promise<DeleteExamSetsResult> {
    if (!can(input.actor.roles, "uploadSets")) {
      return { ok: false, problem: "你的帳號沒有刪除題組的權限" };
    }
    let deleted = 0;
    for (const setId of new Set(input.setIds)) {
      if (!(await this.sets.exists(setId))) continue;
      await this.sets.markDeleted(setId, this.now());
      deleted++;
    }
    return { ok: true, deleted };
  }
}
