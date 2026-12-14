import { z } from "zod";
import type { ExamSet, ExamSetPrivate } from "@/domain/examSet/examSet";
import { isAiVerdict, toPublicTiming } from "@/domain/examSet/bundle";
import type { Slice } from "@/domain/studio/slice";
import type { PaceSettings } from "@/domain/studio/pace";
import type { ListenResult } from "@/domain/studio/issues";
import { ROLES, type RoleVoices } from "@/domain/studio/roleVoice";
import { buildReviewView, type ReviewView } from "@/application/examSet/reviewView";
import {
  narratorVoicesOf,
  type SectionVoices,
} from "@/application/examSet/narratorVoices";
import { parseSetJson, transcriptOf } from "@/application/examSet/parseSetJson";

/**
 * 出題工具 `studio` 輸出的 JSON（格式版本 STUDIO_FORMAT）→ 工作室畫面要的樣子。
 * 只收認得的大版號；格式不對時明講哪個欄位，只有那一套顯示錯誤（story 03 AC-5）。
 */
export const STUDIO_FORMAT = 1;

const str = z.string();
const num = z.number();
const nullable = <T extends z.ZodType>(t: T) => t.nullish().transform((v) => v ?? null);

const bundleState = z.enum(["none", "fresh", "stale", "exam_only"]);
export type BundleState = z.infer<typeof bundleState>;

export type StudioFormatProblem = { code: "studioFormat"; path: string; message: string };

const formatProblems = (e: z.ZodError): StudioFormatProblem[] =>
  e.issues.map((i) => ({
    code: "studioFormat",
    path: i.path.join("."),
    message: i.message,
  }));

const takeSchema = z
  .object({
    n: z.number().int(),
    key: str,
    seed: nullable(num),
    seconds: nullable(num),
    ok: nullable(z.boolean()),
    why: nullable(str),
    score: nullable(num),
    heard: nullable(str),
    at: nullable(str),
    audio: z.boolean(),
  })
  .loose();

const sliceSchema = z
  .object({
    id: str,
    turn: nullable(str),
    kind: z.enum(["say", "spell", "announce"]),
    speaker: str,
    voice: str,
    engine: str,
    text: str,
    key: str,
    start: num,
    end: num,
    long: nullable(z.boolean()),
    gone: nullable(z.boolean()),
    selected: z.number().int(),
    takes: z.array(takeSchema),
    section: nullable(z.number().int()),
  })
  .loose();

const listenSchema = z
  .object({
    stale: z.boolean(),
    wrong: z
      .array(
        z
          .object({
            question_number: nullable(num),
            check: nullable(str),
            level: nullable(str),
            why: nullable(str),
            heard_in: nullable(z.array(str)),
            lines: nullable(z.array(z.object({ turn: nullable(str) }).loose())),
          })
          .loose(),
      )
      .catch([]),
    unclear: z
      .array(z.object({ turn: nullable(str), what: nullable(str) }).loose())
      .catch([]),
  })
  .loose();

const roleSchema = z
  .object({
    section: nullable(z.number().int()),
    role: z.enum(ROLES),
    speller: z.boolean(),
    voice: z
      .object({
        id: str,
        engine: str,
        accent: nullable(str),
        gender: nullable(str),
        age: nullable(str),
      })
      .loose(),
    candidates: z.array(
      z
        .object({
          id: str,
          engine: str,
          can_spell: z.boolean(),
          spell_checked: nullable(z.boolean()),
          current: z.boolean(),
          todo: nullable(z.number().int()),
          audition: z.boolean(),
        })
        .loose(),
    ),
  })
  .loose();

const viewSchema = z.object({
  format: z.literal(STUDIO_FORMAT),
  kind: z.enum(["set", "exam"]),
  id: str,
  stages: nullable(
    z.array(z.object({ stage: str, state: str, reason: nullable(str) }).loose()),
  ),
  draft: z.unknown(),
  draft_missing: nullable(
    z.union([
      z.object({ code: z.literal("missing"), files: z.array(str) }),
      z.object({ code: z.literal("exam_only") }),
    ]),
  ),
  bundle: z.object({
    state: bundleState,
    at: nullable(str),
    problems: z.array(str),
  }),
  slices: nullable(z.array(sliceSchema)),
  listen: nullable(listenSchema),
  pace: z.object({ min_words: z.number().int(), tolerance: num }),
  /** #327 加的欄位（格式版本不升）：舊版出題工具沒有 */
  roles: nullable(z.array(roleSchema)),
});

export type StageState = { stage: string; state: string; reason: string | null };

export type StudioSetView = {
  kind: "set" | "exam";
  id: string;
  /** 審題畫面（和老師審稿頁同一份）；還沒有錄音、單選配對還沒組成完整考卷時是 null */
  review: ReviewView | null;
  /** 為什麼還沒有審題畫面 */
  missing: { code: "missing"; files: string[] } | { code: "exam_only" } | null;
  /** 草稿格式不對（哪個欄位） */
  invalid: StudioFormatProblem[];
  voices: SectionVoices[];
  stages: StageState[];
  bundle: { state: BundleState; at: string | null; problems: string[] };
  /** 片段（完整考卷是四段的片段，編號有 s{段}- 前綴、時間是整份考卷的）；一句一片之前錄的是 null */
  slices: Slice[] | null;
  listen: ListenResult | null;
  pace: PaceSettings;
  /** 錄音的指紋，換了錄音網址就跟著換（瀏覽器不會播到舊的） */
  audioVersion: string | null;
  /** 用到這套題組的完整考卷（打包題組時一起重組，#372）；完整考卷本身是空陣列 */
  exams: string[];
  /** 每個角色的聲音和能換的聲音（#327，完整考卷照段）；沒有片段紀錄（不能只重錄一個角色）是 null */
  roles: RoleVoices[] | null;
};

function toRole(r: z.infer<typeof roleSchema>): RoleVoices {
  return {
    section: r.section,
    role: r.role,
    speller: r.speller,
    voice: {
      id: r.voice.id,
      engine: r.voice.engine,
      accent: r.voice.accent,
      gender: r.voice.gender,
      age: r.voice.age,
    },
    candidates: r.candidates.map((c) => ({
      id: c.id,
      engine: c.engine,
      canSpell: c.can_spell,
      spellChecked: c.spell_checked ?? false,
      current: c.current,
      toRecord: c.todo ?? 0,
      audition: c.audition,
    })),
  };
}

function toSlice(s: z.infer<typeof sliceSchema>): Slice {
  return {
    id: s.id,
    turn: s.turn,
    kind: s.kind,
    speaker: s.speaker,
    voice: s.voice,
    engine: s.engine,
    text: s.text,
    start: s.start,
    end: s.end,
    long: s.long ?? false,
    gone: s.gone ?? false,
    selected: s.selected,
    section: s.section,
    takes: s.takes.map((t) => ({
      n: t.n,
      seed: t.seed,
      seconds: t.seconds,
      ok: t.ok,
      why: t.why || null,
      score: t.score,
      heard: t.heard,
      at: t.at,
      outdated: t.key !== s.key,
      audio: t.audio,
    })),
  };
}

function toListen(l: z.infer<typeof listenSchema>): ListenResult {
  return {
    stale: l.stale,
    wrong: l.wrong.map((w) => ({
      questionNumber: w.question_number,
      check: w.check,
      level: w.level,
      why: w.why ?? "",
      turns: [
        ...new Set([
          ...(w.lines ?? []).flatMap((x) => (x.turn ? [x.turn] : [])),
          ...(w.heard_in ?? []),
        ]),
      ],
    })),
    unclear: l.unclear.map((u) => ({ turn: u.turn, what: u.what ?? "" })),
  };
}

/** 草稿（和打包的 set.json 同格式）→ 審稿頁的資料。工作室不存資料庫，題組狀態、上傳者是固定值 */
function reviewOf(
  draft: unknown,
):
  | { ok: true; review: ReviewView; voices: SectionVoices[]; audio: string }
  | { ok: false; problems: StudioFormatProblem[] } {
  const parsed = parseSetJson(draft);
  if (!parsed.ok)
    return {
      ok: false,
      problems: parsed.problems.map((p) => ({ ...p, code: "studioFormat" })),
    };
  const b = parsed.bundle;
  const verdict = b.provenance.ai_review?.verdict;
  const set: ExamSet = {
    setId: b.set_id,
    title: b.title,
    topic: b.topic,
    questionCount: b.question_count,
    paper: b.paper,
    timing: toPublicTiming(b.timing),
    audioKey: "",
    aiVerdict: isAiVerdict(verdict) ? verdict : "needs_human",
    schemaMinor: b.schema_minor ?? 0,
    status: "pending_review",
    access: "unlisted",
    uploadedBy: "studio",
    uploadedAt: new Date(0),
    deletedAt: null,
    unlistedAt: null,
  };
  const secret: ExamSetPrivate = {
    setId: b.set_id,
    answers: b.answers,
    provenance: b.provenance,
    transcript: transcriptOf(b),
  };
  try {
    const review = buildReviewView(set, secret, null);
    return {
      ok: true,
      review,
      voices: narratorVoicesOf(secret, review.fullPaper !== null),
      audio: b.audio.sha256,
    };
  } catch (e) {
    if (e instanceof z.ZodError) return { ok: false, problems: formatProblems(e) };
    throw e;
  }
}

export function parseStudioView(
  raw: unknown,
): { ok: true; view: StudioSetView } | { ok: false; problems: StudioFormatProblem[] } {
  const parsed = viewSchema.safeParse(raw);
  if (!parsed.success) return { ok: false, problems: formatProblems(parsed.error) };
  const v = parsed.data;
  const r = v.draft == null ? null : reviewOf(v.draft);
  return {
    ok: true,
    view: {
      kind: v.kind,
      id: v.id,
      review: r?.ok ? r.review : null,
      missing: v.draft_missing,
      invalid: r && !r.ok ? r.problems : [],
      voices: r?.ok ? r.voices : [],
      stages: v.stages ?? [],
      bundle: v.bundle,
      slices: v.slices?.map(toSlice) ?? null,
      listen: v.listen ? toListen(v.listen) : null,
      pace: { minWords: v.pace.min_words, tolerance: v.pace.tolerance },
      audioVersion: r?.ok ? r.audio.slice(0, 12) : null,
      exams: [],
      roles: v.roles?.map(toRole) ?? null,
    },
  };
}
