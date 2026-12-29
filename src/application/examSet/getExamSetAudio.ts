import { can } from "@/domain/account/permission";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import { rolesOf, type Actor } from "@/application/shared/actor";
import type { AudioStorage, RateLimiter } from "./ports";

/**
 * 錄音網址的有效時間：10 分鐘。
 * 播放器拿到網址後馬上開始下載；中途過期或斷線，播放器會回網站拿新的（自動重試）。
 */
export const AUDIO_URL_TTL_SECONDS = 10 * 60;

/** 同一個人 10 分鐘內最多拿幾次錄音網址（防止拿網址去狂刷儲存空間） */
export const AUDIO_URL_LIMIT = 20;
export const AUDIO_URL_WINDOW_MS = 10 * 60_000;
/** 成績頁聽答案那句（#410）：會重複按、一題一題聽，給多一點 */
export const RESULT_AUDIO_URL_LIMIT = 60;

/** 錄音拿來做什麼。次數分開計：在成績頁聽很多次，不會害同一個人考試時拿不到錄音 */
export type AudioPurpose = "exam" | "result";

const URL_QUOTA: Record<AudioPurpose, { key: string; limit: number }> = {
  exam: { key: "audio", limit: AUDIO_URL_LIMIT },
  result: { key: "audio:result", limit: RESULT_AUDIO_URL_LIMIT },
};

/** 錄音怎麼給：轉到儲存空間的網址、由網站自己送出，或拿太多次被擋 */
export type AudioSource =
  | { kind: "url"; url: string }
  | { kind: "bytes"; bytes: Uint8Array }
  | { kind: "limited" };

/**
 * 依錄音檔的位置給錄音（審稿、考試、成績頁共用）：儲存空間給得出短效網址就給網址（要過次數限制），
 * 給不出就由網站自己送出。權限要在呼叫前就檢查完。
 */
export async function audioSourceOf(
  storage: AudioStorage,
  limiter: RateLimiter,
  audioKey: string,
  /** 用來算次數的身分：帳號、路人的瀏覽器識別或 IP 雜湊；都沒有就算同一個「不知名」 */
  requester: string | null,
  /** 審稿、考試用同一份次數；成績頁另計 */
  purpose: AudioPurpose = "exam",
): Promise<AudioSource | null> {
  const url = await storage.downloadUrl(audioKey, AUDIO_URL_TTL_SECONDS);
  if (url) {
    const quota = URL_QUOTA[purpose];
    const ok = await limiter.hit(
      `${quota.key}:${requester ?? "anonymous"}`,
      quota.limit,
      AUDIO_URL_WINDOW_MS,
    );
    return ok ? { kind: "url", url } : { kind: "limited" };
  }
  const bytes = await storage.get(audioKey);
  return bytes ? { kind: "bytes", bytes } : null;
}

/**
 * 審稿用的題組錄音：只給有審稿權限的人，已刪除的題組不給（#345）。
 * 考生的錄音不走這裡，憑作答拿（GetAttemptAudio）。
 * 不能聽一律回 null（呼叫端回 404，不透露題組存不存在）。
 */
export class GetExamSetAudio {
  constructor(
    private readonly sets: ExamSetRepository,
    private readonly storage: AudioStorage,
    private readonly limiter: RateLimiter,
  ) {}

  async execute(input: {
    actor: Actor;
    setId: string;
    requester: string | null;
  }): Promise<AudioSource | null> {
    if (!can(rolesOf(input.actor), "reviewSets")) return null;
    const set = await this.sets.findById(input.setId);
    if (!set) return null;
    return audioSourceOf(this.storage, this.limiter, set.audioKey, input.requester);
  }
}
