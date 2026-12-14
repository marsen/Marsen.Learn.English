import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import {
  audioKeyFor,
  bundleProblems,
  isAiVerdict,
  toPublicTiming,
  transcriptProblems,
} from "@/domain/examSet/bundle";
import type { ExamSet, ExamSetPrivate } from "@/domain/examSet/examSet";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { minutesUntilOverwritable, overwriteBlockOf } from "@/domain/examSet/listing";
import { isPastDeadline } from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { Sha256 } from "@/application/shared/ports";
import { AnswerKeyUnusableError, handIn } from "@/application/exam/handIn";
import type { AudioStorage } from "./ports";
import { parseSetJson, transcriptOf } from "./parseSetJson";
import { parseAnswerKey } from "./answerKey";
import type { UploadExamSetResult, UploadProblem } from "./examSetResult";

/**
 * 管理員上傳一套題組（set.json + 錄音）。
 * - 只有「上傳題目」權限的帳號能用
 * - AI 審稿有疑慮（needs_human）的照樣收下，狀態是「待老師審稿」
 * - 編號（set_id）就是 id，網站不改編號。同編號再上傳（#364）：
 *   - 已刪除的：擋下 setIdTaken（#345 規則不變）
 *   - 上架中、下架中（下架未滿 1 小時）：擋下 setListed／setUnlisting，規則在 listing.ts
 *   - 已下架：覆蓋。這套題還沒交卷的作答，過期的先用「舊的」答案卡結算成白卷；還在考的擋下 setInUse。
 *     覆蓋＝整套換掉、待審、下架，目前的審稿意見清掉（審稿紀錄保留）；覆蓋前開始的作答成績卡不配新題目卷（setReplacedSince）
 * - 逐字稿（2.1 起的 transcript）只存在私密部分，考生拿不到
 * 寫入順序：先存錄音、再存資料；資料存失敗時錄音只是多一個沒人用的檔案，不會出現「有題目沒錄音」。
 */
export class UploadExamSet {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly attempts: AttemptRepository,
    private readonly storage: AudioStorage,
    private readonly sha256: Sha256,
    /** 下架後多久才能同編號覆蓋（#364，SET_UNLIST_WAIT_SECONDS） */
    private readonly unlistWaitMs: number,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    actor: Account;
    setJsonText: string;
    audio: Uint8Array;
  }): Promise<UploadExamSetResult> {
    if (!can(input.actor.roles, "uploadSets")) {
      return { ok: false, problems: [{ code: "forbidden" }] };
    }

    let raw: unknown;
    try {
      raw = JSON.parse(input.setJsonText);
    } catch {
      return { ok: false, problems: [{ code: "invalidJson" }] };
    }
    // 完整考卷（3.0）先轉成和 2.x 一樣的形狀，之後的檢查、存法都一樣
    const parsed = parseSetJson(raw);
    if (!parsed.ok) return { ok: false, problems: parsed.problems };
    const b = parsed.bundle;

    const sha = this.sha256.hex(input.audio);
    const aiVerdict = b.provenance.ai_review?.verdict;
    const problems: UploadProblem[] = bundleProblems({
      schemaVersion: b.schema_version,
      declaredAudio: { bytes: b.audio.bytes, sha256: b.audio.sha256 },
      actualAudio: { bytes: input.audio.byteLength, sha256: sha },
      validateOk: b.provenance.validate?.ok === true,
      aiVerdict,
    });
    // 答案卡要能拿來批改（例如答案規則必須是認得的），不然上傳後考生交卷會批改不了
    const key = parseAnswerKey(b.answers);
    if (!key.ok) problems.push(...key.problems);
    // 逐字稿（2.1 起）：可有可無；有的話要跟時間軸、答案卡對得上
    const transcript = transcriptOf(b);
    if (transcript && key.ok) {
      const timingTurnIds = b.timing.events
        .filter((e) => e.type === "turn" && typeof e.id === "string")
        .map((e) => e.id as string);
      problems.push(
        ...transcriptProblems(
          transcript,
          timingTurnIds,
          key.entries.map((e) => e.questionId),
        ),
      );
    }
    if (problems.length > 0 || !isAiVerdict(aiVerdict)) return { ok: false, problems };

    const audioKey = audioKeyFor(b.set_id, sha);
    const next: ExamSet = {
      setId: b.set_id,
      title: b.title,
      topic: b.topic,
      questionCount: b.question_count,
      paper: b.paper,
      timing: toPublicTiming(b.timing),
      audioKey,
      aiVerdict,
      schemaMinor: b.schema_minor ?? 0,
      status: "pending_review",
      access: "unlisted", // 新上傳先下架，管理員上架後進可解鎖池（#370，老師平行審稿）
      uploadedBy: input.actor.id,
      uploadedAt: this.now(),
      deletedAt: null,
      unlistedAt: null,
    };
    const nextSecret: ExamSetPrivate = {
      setId: b.set_id,
      answers: b.answers,
      provenance: b.provenance,
      transcript,
    };
    const done = { ok: true as const, setId: b.set_id, title: b.title, aiVerdict };
    if (!(await this.sets.idTaken(b.set_id))) {
      await this.storage.put(audioKey, input.audio, "audio/mpeg");
      await this.sets.save(next, nextSecret);
      return { ...done, replaced: false };
    }

    // 同編號覆蓋（#364）：只有已下架、沒人在考的才換
    const setId = b.set_id;
    const now = next.uploadedAt;
    const current = await this.sets.findForAttempt(setId);
    const block = current
      ? overwriteBlockOf(current, now, this.unlistWaitMs)
      : "setDeleted";
    if (!current || block === "setDeleted")
      return { ok: false, problems: [{ code: "setIdTaken", setId }] };
    if (block === "setListed")
      return { ok: false, problems: [{ code: "setListed", setId }] };
    if (block === "setUnlisting") {
      const minutes = minutesUntilOverwritable(current, now, this.unlistWaitMs) ?? 1;
      return { ok: false, problems: [{ code: "setUnlisting", setId, minutes }] };
    }
    if (await this.stillInUse(current, now))
      return { ok: false, problems: [{ code: "setInUse", setId }] };

    // 錄音換了才另存新檔（舊檔留著）；下架時間沿用覆蓋前的（還是已下架，傳錯可以馬上再覆蓋）
    if (audioKey !== current.audioKey)
      await this.storage.put(audioKey, input.audio, "audio/mpeg");
    const replaced = await this.sets.replace(
      { ...next, unlistedAt: current.unlistedAt },
      nextSecret,
      current.unlistedAt,
    );
    // 檢查完到寫入之間被上架（又下架）：不寫入，照上架中回報
    if (!replaced) return { ok: false, problems: [{ code: "setListed", setId }] };
    return { ...done, replaced: true };
  }

  /**
   * 覆蓋前看這套題還沒交卷的作答（所有人的）：
   * - 過期的先用「舊的」答案卡結算成白卷（跟 SettleOverdueAttempts 一樣），不然覆蓋後才結算會用新答案卡、新題數批改
   * - 還在期限內的（有人還在考）→ 回 true，不覆蓋。下架 1 小時後照理不會有；這裡擋的是 #364 之前下架（沒記下架時間）、
   *   開始考試和下架剛好同時發生這類縫
   * 答案卡壞掉、結算不了的不擋（照舊記 log 跳過，跟 SettleOverdueAttempts 一致）
   */
  private async stillInUse(current: ExamSet, now: Date): Promise<boolean> {
    const pending = await this.attempts.listUnsubmittedBySet(current.setId);
    let inUse = false;
    for (const attempt of pending) {
      if (!isPastDeadline(attempt.startedAt, current.timing.totalSeconds, now)) {
        inUse = true;
        continue;
      }
      try {
        await handIn(this.sets, this.attempts, attempt, {}, now);
      } catch (e) {
        if (!(e instanceof AnswerKeyUnusableError)) throw e;
        console.error(`[uploadExamSet] 作答 ${attempt.id} 覆蓋前沒有結算：${e.message}`);
      }
    }
    return inUse;
  }
}
