import type { PublicTiming, Transcript } from "@/domain/examSet/examSet";
import type { AudioClip, ResultEvidence } from "./examResult";

/**
 * 每一題答案的依據：出自逐字稿哪一句（說話者、整句）、那句裡的引文，和那句在錄音的起訖（#410）。
 * 含答案線索：只能在有「看正解」權限時呼叫（見 GetAttemptResult）。
 * 依據指到的句子在逐字稿裡找不到，這題就沒有依據；時間軸對不到只是沒有起訖，文字照給。
 */
export function evidenceByQuestion(
  transcript: Transcript | null,
  timing: PublicTiming,
): Map<string, ResultEvidence> {
  const out = new Map<string, ResultEvidence>();
  if (!transcript) return out;
  const turns = new Map(transcript.turns.map((t) => [t.id, t]));
  for (const e of transcript.evidence) {
    const turn = turns.get(e.turn);
    if (turn)
      out.set(e.questionId, {
        speaker: turn.speaker,
        text: turn.text,
        quote: e.quote,
        clip: clipOf(timing, e.turn),
      });
  }
  return out;
}

/**
 * 那一句在錄音的起訖：時間軸 type=turn 事件的 start、end 原樣。
 * 停在自己的 end（不是下一句的開始）：中間的停頓、下一位說話者都不會念到。
 */
function clipOf(
  { totalSeconds, events }: PublicTiming,
  turnId: string,
): AudioClip | null {
  const event = events.find((e) => e.type === "turn" && e.id === turnId);
  if (!event) return null;
  // 時間軸是 set.json 原樣存的 JSON，型別不保證是數字
  const { start, end } = event;
  if (!Number.isFinite(start) || !Number.isFinite(end)) return null;
  const clip = { start, end } as AudioClip;
  return clip.start >= 0 && clip.end > clip.start && clip.end <= totalSeconds
    ? clip
    : null;
}
