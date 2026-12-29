import type { ExamAccess, PublicTiming } from "@/domain/examSet/examSet";
import type { GradeResult } from "@/domain/exam/grading";
import type { HoldingSource } from "@/domain/collection/holding";
import type { SectionScore, SectionTitle } from "@/domain/examSet/fullExam";
import type { ChoiceOption, FullPaperView, PaperPart, PaperView } from "./paperView";

/** 考卷清單上的一張 */
export type AvailableExam = {
  setId: string;
  title: string;
  questionCount: number;
  access: ExamAccess;
  /** 錄音長度（秒），開始前告訴考生大約要考多久 */
  totalSeconds: number;
  /** 完整考卷各段的標題（分辨不同套用）；單段考卷是空陣列 */
  sections: SectionTitle[];
  /** 登入的人自己考過的紀錄；路人、沒考過、沒有考試紀錄權限是 null */
  mine: MyExamStats | null;
  /** 學生自己擁有的這份是怎麼來的（#385）；沒擁有、不是學生、來源不認得是 null */
  source: HoldingSource | null;
};

/** 我在這張考卷的成績（考卷清單用） */
export type MyExamStats = {
  /** 交卷次數 */
  count: number;
  /** 最高分（答對題數）與滿分 */
  bestScore: number;
  total: number;
  /** 完整考卷才有：最高級分；單段是 null */
  bestBand: number | null;
};

/** 開始考試後給考生的內容：題目卷、時間軸。不含答案、不含逐字稿 */
export type ExamSheet = {
  attemptId: string;
  setId: string;
  title: string;
  paper: PaperView;
  /** 完整考卷（四個 section）才有；有的話畫面照這個畫，paper 是空的 */
  fullPaper: FullPaperView | null;
  timing: PublicTiming;
};

export type StartExamResult =
  { ok: true; sheet: ExamSheet } | { ok: false; reason: "not_available" };

export type SubmitExamResult =
  /** overdue：超過期限才交，送來的答案沒用，記成白卷 */
  | { ok: true; attemptId: string; overdue: boolean }
  | { ok: false; reason: "not_found" | "already_submitted" };

/** 結果卡上的題目（題目卷整理出來的，考生本來就看得到） */
export type ResultPrompt =
  | { kind: "form"; heading: string | null; label: string | null; parts: PaperPart[] }
  | { kind: "choice"; stem: string; options: ChoiceOption[] }
  | { kind: "matching"; text: string; options: ChoiceOption[] };

/** 一段錄音的起訖（秒） */
export type AudioClip = { start: number; end: number };

/** 一題答案的依據：出自逐字稿哪一句，和那句裡的引文（含答案線索，只給有「看正解」權限的人） */
export type ResultEvidence = {
  speaker: string;
  text: string;
  quote: string;
  /** 這一句在錄音的哪裡（#410 聽答案那句）；時間軸沒有、或時間不合理是 null，就不給播放按鈕 */
  clip: AudioClip | null;
};

/** 結果頁的一題。沒有「看正解」權限時 expected 為 null、accepted 為空（正解根本不會送出伺服器） */
export type QuestionResultView = Omit<GradeResult["results"][number], "expected"> & {
  expected: string | null;
  /** 題目；題目卷找不到這題（題組刪了、格式不認得）是 null */
  prompt: ResultPrompt | null;
  /** 完整考卷：在 Section 幾；2.x 是 null */
  section: number | null;
  /** 逐字稿與依據：沒有「看正解」權限一律 null（伺服器根本不讀），題組沒有逐字稿也是 null */
  evidence: ResultEvidence | null;
};

/** 結果頁：分數與每題對錯；有權限才附正解 */
export type AttemptResultView = {
  attemptId: string;
  setId: string;
  title: string;
  submittedAt: Date;
  score: number;
  total: number;
  answerKeyVisible: boolean;
  results: QuestionResultView[];
  /** 完整考卷才有：每個 section 對幾題；2.x 是空陣列 */
  sections: SectionScore[];
  /** 滿分 40 題的完整考卷才有：換算的雅思級分（估算）；其他是 null */
  band: number | null;
};

/** 考試紀錄的一筆 */
export type AttemptRecord = {
  attemptId: string;
  setId: string;
  title: string;
  submittedAt: Date;
  score: number;
  total: number;
  /** 完整考卷才有：換算的雅思級分（估算）；單段是 null */
  band: number | null;
};
