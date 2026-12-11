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
import type { Sha256 } from "@/application/shared/ports";
import type { AudioStorage } from "./ports";
import { parseSetJson, transcriptOf } from "./parseSetJson";
import { parseAnswerKey } from "./answerKey";
import type { UploadExamSetResult, UploadProblem } from "./examSetResult";

/**
 * 管理員上傳一套題組（set.json + 錄音）。
 * - 只有「上傳題目」權限的帳號能用
 * - AI 審稿有疑慮（needs_human）的照樣收下，狀態是「待老師審稿」
 * - 編號（set_id）就是 id：用過的（含已刪除的）一律擋下回 setIdTaken，不覆蓋、網站也不改編號（#345）。
 *   覆蓋會換掉考過、正在考的人的那一份；改版＝出題工具給新編號重新上傳，舊的由管理員刪除
 * - 逐字稿（2.1 起的 transcript）只存在私密部分，考生拿不到
 * 寫入順序：先存錄音、再存資料；資料存失敗時錄音只是多一個沒人用的檔案，不會出現「有題目沒錄音」。
 */
export class UploadExamSet {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly storage: AudioStorage,
    private readonly sha256: Sha256,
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
      access: "unlisted", // 新上傳先下架，老師通過後由管理員上架
      uploadedBy: input.actor.id,
      uploadedAt: this.now(),
      deletedAt: null,
    };
    const nextSecret: ExamSetPrivate = {
      setId: b.set_id,
      answers: b.answers,
      provenance: b.provenance,
      transcript,
    };
    if (await this.sets.idTaken(b.set_id))
      return { ok: false, problems: [{ code: "setIdTaken", setId: b.set_id }] };

    await this.storage.put(audioKey, input.audio, "audio/mpeg");
    await this.sets.save(next, nextSecret);
    return { ok: true, setId: b.set_id, title: b.title, aiVerdict };
  }
}
