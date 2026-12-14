import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import { isExamAccess } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { unlistedAtAfter } from "@/domain/examSet/listing";

export type SetExamAccessResult = { ok: true } | { ok: false; problem: string };

/**
 * 管理員設定考卷開放對象（公開／上架／下架）。
 * 公開全站只有一張（設新的一張時，原本的改成上架），不用等審稿；上架就進可解鎖池（#370，不用等審稿），
 * 學生拿到才考得到，老師不用擁有就考得到（#377）。
 * 從上架改成下架時記下架時間（#364）：滿 1 小時才能同編號覆蓋。
 */
export class SetExamAccess {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    actor: Account;
    setId: string;
    access: unknown;
  }): Promise<SetExamAccessResult> {
    if (!can(input.actor.roles, "setExamAccess")) {
      return { ok: false, problem: "你的帳號沒有設定考卷開放對象的權限" };
    }
    if (!isExamAccess(input.access))
      return { ok: false, problem: "開放對象只能是公開或會員" };
    const current = await this.sets.findById(input.setId);
    if (!current) return { ok: false, problem: "找不到這套題" };
    await this.sets.setAccess(
      input.setId,
      input.access,
      unlistedAtAfter(current, input.access, this.now()),
    );
    return { ok: true };
  }
}
