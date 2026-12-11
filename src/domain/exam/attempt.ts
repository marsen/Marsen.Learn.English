import type { GradeResult } from "./grading";

/**
 * 一次作答（純資料）。
 * - 路人的作答沒有帳號（accountId 為 null），靠作答 id（隨機 UUID，猜不到）找回
 * - 交卷後答案就不能再改
 */
export type Attempt = {
  id: string;
  setId: string;
  accountId: string | null;
  /** 路人作答時，那個瀏覽器的識別（雜湊過的）；登入後作答會移到帳號名下 */
  guestId: string | null;
  /** 題號（例如 q01）→ 考生寫的答案 */
  answers: Record<string, string> | null;
  /** 交卷時就批改好的結果 */
  result: GradeResult | null;
  startedAt: Date;
  submittedAt: Date | null;
};

/**
 * 考試時間的緩衝（秒）：期限＝開始時間＋錄音長度＋緩衝（和真實雅思聽力一樣多 10 分鐘）。
 * 緩衝只定義在這裡。
 */
export const EXAM_GRACE_SECONDS = 10 * 60;

/** 這次作答的交卷期限：開始時間＋錄音長度（秒）＋緩衝 */
export function examDeadline(startedAt: Date, audioSeconds: number): Date {
  return new Date(startedAt.getTime() + (audioSeconds + EXAM_GRACE_SECONDS) * 1000);
}

/**
 * 現在是否已超過交卷期限（剛好到期限還算期限內）。
 * 錄音長度不是正數（舊資料壞掉）時不套期限：當作沒過期，照常用送來的答案交卷。
 */
export function isPastDeadline(
  startedAt: Date,
  audioSeconds: number,
  now: Date,
): boolean {
  if (!(audioSeconds > 0)) return false;
  return now.getTime() > examDeadline(startedAt, audioSeconds).getTime();
}

/**
 * 這次作答還在考（還沒交卷、也還沒過期限）：考試中要用的東西（錄音、續考）只在這段時間給（#345）。
 * 錄音長度不是正數時沒有期限，跟 isPastDeadline 一致。
 */
export function isInProgress(
  attempt: Pick<Attempt, "startedAt" | "submittedAt">,
  audioSeconds: number,
  now: Date,
): boolean {
  return (
    attempt.submittedAt === null && !isPastDeadline(attempt.startedAt, audioSeconds, now)
  );
}

/** 每格答案最多幾個字（擋掉亂塞的資料） */
export const MAX_ANSWER_LENGTH = 100;

/**
 * 這個人能不能動這次作答：
 * - 有帳號的作答只有本人能動
 * - 路人的作答只有當初那個瀏覽器能動（看 guestId），別人拿到網址也看不到
 */
export function ownsAttempt(
  attempt: Attempt,
  who: { accountId: string | null; guestId: string | null },
): boolean {
  if (attempt.accountId !== null) return attempt.accountId === who.accountId;
  return attempt.guestId !== null && attempt.guestId === who.guestId;
}

/** 整理交卷內容：只收這張考卷的題號，去頭尾空白、截斷過長的答案，沒寫的題目記成空字串 */
export function normalizeAnswers(
  raw: Record<string, unknown>,
  questionIds: readonly string[],
): Record<string, string> {
  const out: Record<string, string> = {};
  for (const id of questionIds) {
    const v = raw[id];
    out[id] = typeof v === "string" ? v.trim().slice(0, MAX_ANSWER_LENGTH) : "";
  }
  return out;
}

/**
 * 開始作答之後題組被覆蓋上傳過（題組的上傳時間比開始作答晚）：
 * 現在的題目卷、逐字稿已經不是當時考的那份，成績卡不能拿來配舊作答。
 */
export function setReplacedSince(
  attempt: Pick<Attempt, "startedAt">,
  uploadedAt: Date,
): boolean {
  return uploadedAt.getTime() > attempt.startedAt.getTime();
}
