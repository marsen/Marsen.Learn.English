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
  /** 這個編號是已刪除的題組用過的：不覆蓋（#345 規則不變） */
  | { code: "setIdTaken"; setId: string }
  /** 同編號的題組上架中：要先下架，滿 1 小時才能覆蓋（#364） */
  | { code: "setListed"; setId: string }
  /** 同編號的題組下架中：還要 minutes 分鐘才能覆蓋（#364） */
  | { code: "setUnlisting"; setId: string; minutes: number }
  /** 同編號的題組還有人在考（沒交卷、期限內）：等考完才能覆蓋（#364） */
  | { code: "setInUse"; setId: string }
  | { code: "schemaField"; path: string; message: string };

export type UploadExamSetResult =
  /** replaced：同編號覆蓋（#364）；false 是新編號 */
  | { ok: true; setId: string; title: string; aiVerdict: AiVerdict; replaced: boolean }
  | { ok: false; problems: UploadProblem[] };
