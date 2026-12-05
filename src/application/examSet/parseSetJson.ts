import type { Transcript } from "@/domain/examSet/examSet";
import { FULL_EXAM_SCHEMA_VERSION } from "@/domain/examSet/bundle";
import { setJsonSchema, type SetJson } from "./setJsonSchema";
import { parseFullExam } from "./fullExamJson";

export type SchemaProblem = { code: "schemaField"; path: string; message: string };

export type ParseSetJsonResult =
  { ok: true; bundle: SetJson } | { ok: false; problems: SchemaProblem[] };

const isFullExamJson = (raw: unknown) =>
  typeof raw === "object" &&
  raw !== null &&
  (raw as { schema_version?: unknown }).schema_version === FULL_EXAM_SCHEMA_VERSION;

/**
 * 讀 set.json：完整考卷（3.0）先轉成和 2.x 一樣的形狀。只檢查外型，不檢查能不能上傳。
 * 上傳（UploadExamSet）和工作室（#291，還沒打包的草稿）用同一份。
 */
export function parseSetJson(raw: unknown): ParseSetJsonResult {
  if (isFullExamJson(raw)) {
    const full = parseFullExam(raw);
    return full.ok ? { ok: true, bundle: full.bundle } : full;
  }
  const parsed = setJsonSchema.safeParse(raw);
  if (parsed.success) return { ok: true, bundle: parsed.data };
  return {
    ok: false,
    problems: parsed.error.issues.map((i) => ({
      code: "schemaField" as const,
      path: i.path.join("."),
      message: i.message,
    })),
  };
}

/** 逐字稿與答案出處（2.1 起，可有可無） */
export function transcriptOf(b: SetJson): Transcript | null {
  if (!b.transcript) return null;
  return {
    turns: b.transcript.turns.map((t) => ({
      id: t.id,
      speaker: t.speaker,
      text: t.text,
    })),
    evidence: b.transcript.evidence.map((e) => ({
      questionId: e.question_id,
      turn: e.turn,
      quote: e.quote,
    })),
  };
}
