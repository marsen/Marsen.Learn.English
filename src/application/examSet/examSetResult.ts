import type { AiVerdict } from "@/domain/examSet/examSet";
import type { BundleProblem, TranscriptProblem } from "@/domain/examSet/bundle";
import type { AnswerKeyProblem } from "./answerKey";

/** 上傳失敗的原因（代碼；文字在翻譯檔 errors.upload.*） */
export type UploadProblem =
  | BundleProblem
  | TranscriptProblem
  | AnswerKeyProblem
  | { code: "notLoggedIn" }
  | { code: "forbidden" }
  | { code: "missingFiles" }
  | { code: "invalidJson" }
  /** 這個編號用過了（含已刪除的題組）：編號就是 id，不覆蓋（#345） */
  | { code: "setIdTaken"; setId: string }
  | { code: "schemaField"; path: string; message: string };

export type UploadExamSetResult =
  | { ok: true; setId: string; title: string; aiVerdict: AiVerdict }
  | { ok: false; problems: UploadProblem[] };
