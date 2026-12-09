import type { Transcript } from "@/domain/examSet/examSet";
import type { ResultEvidence } from "./examResult";

/**
 * 每一題答案的依據：出自逐字稿哪一句（說話者、整句）和那句裡的引文。
 * 含答案線索：只能在有「看正解」權限時呼叫（見 GetAttemptResult）。
 * 依據指到的句子在逐字稿裡找不到，這題就沒有依據。
 */
export function evidenceByQuestion(
  transcript: Transcript | null,
): Map<string, ResultEvidence> {
  const out = new Map<string, ResultEvidence>();
  if (!transcript) return out;
  const turns = new Map(transcript.turns.map((t) => [t.id, t]));
  for (const e of transcript.evidence) {
    const turn = turns.get(e.turn);
    if (turn)
      out.set(e.questionId, { speaker: turn.speaker, text: turn.text, quote: e.quote });
  }
  return out;
}
