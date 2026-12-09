import { canTake } from "@/domain/examSet/access";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { rolesOf, type Actor } from "@/application/shared/actor";
import type { AvailableExam } from "./examResult";
import { toAvailableExam } from "./listAvailableExams";

/**
 * 打開考卷頁的結果：
 * - login：路人開的不是公開考卷（含不存在的編號）→ 先去登入，登入後回來再判斷
 * - notFound：登入了但不能考（不存在、沒開放、只有管理員身分…）→ 共用錯誤頁，不分是哪一種
 */
export type OpenExamResult =
  { ok: true; exam: AvailableExam } | { ok: false; reason: "login" | "notFound" };

/** 打開考卷頁：能不能看只在這裡判斷（#335）。 */
export class OpenExam {
  constructor(private readonly sets: ExamSetRepository) {}

  async execute(input: { actor: Actor; setId: string }): Promise<OpenExamResult> {
    if (!input.actor) {
      // 路人只看得到唯一的公開考卷；不用編號查資料庫，存不存在都看不出來
      const trial = await this.sets.findPublic();
      return trial && trial.setId === input.setId && canTake([], trial)
        ? { ok: true, exam: toAvailableExam(trial) }
        : { ok: false, reason: "login" };
    }
    const set = await this.sets.findById(input.setId);
    if (!set || !canTake(rolesOf(input.actor), set))
      return { ok: false, reason: "notFound" };
    return { ok: true, exam: toAvailableExam(set) };
  }
}
