import {
  examDeadline,
  isPastDeadline,
  normalizeAnswers,
  type Attempt,
} from "@/domain/exam/attempt";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import { grade } from "@/domain/exam/grading";
import { blanksOf } from "@/domain/exam/paper";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { parseAnswerKey } from "@/application/examSet/answerKey";

/** 題組的答案卡無法批改（資料壞掉）：交卷時是意外，結算時跳過這一筆 */
export class AnswerKeyUnusableError extends Error {}

/**
 * 交一次作答（SubmitExam 與 SettleOverdueAttempts 共用）：
 * - 期限內：用送來的答案，交卷時間是現在
 * - 超過期限：不管送來什麼都當白卷（0 分），交卷時間記期限時間（#293）
 * 錄音長度用題組時間軸的 totalSeconds（上傳時從 set.json 的 total_seconds 存下）。
 * 題組下架、刪除（刪除標記）都照樣交得了：讀的是這次作答的那套題（findForAttempt，#345）。
 * 資料庫裡真的沒有這套題（舊版程式真刪的）回 null；已經交過回 already_submitted。
 */
export async function handIn(
  sets: ExamSetRepository,
  attempts: AttemptRepository,
  attempt: Attempt,
  rawAnswers: Record<string, unknown>,
  now: Date,
): Promise<"submitted" | "submitted_blank" | "already_submitted" | null> {
  const [set, secret] = await Promise.all([
    sets.findForAttempt(attempt.setId),
    sets.findPrivate(attempt.setId),
  ]);
  if (!set || !secret) return null;
  const key = parseAnswerKey(secret.answers);
  if (!key.ok)
    throw new AnswerKeyUnusableError(
      `題組 ${set.setId} 的答案卡無法批改：${key.problems.map((p) => `${p.path} ${p.message}`).join("；")}`,
    );

  const audioSeconds = set.timing.totalSeconds;
  const overdue = isPastDeadline(attempt.startedAt, audioSeconds, now);
  const answers = normalizeAnswers(overdue ? {} : rawAnswers, blanksOf(set.paper));
  const saved = await attempts.submit(
    attempt.id,
    answers,
    grade(key.entries, answers),
    overdue ? examDeadline(attempt.startedAt, audioSeconds) : now,
  );
  if (!saved) return "already_submitted";
  return overdue ? "submitted_blank" : "submitted";
}
