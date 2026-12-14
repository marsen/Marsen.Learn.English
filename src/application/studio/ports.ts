import type { Role } from "@/domain/studio/roleVoice";

/**
 * 工作室（#291）用到的出題工具（generator/）。只在本機、而且設定了出題資料夾（results）時才有。
 * 讀的資料來自 `python -m src studio`（給程式讀的 JSON，格式見 generator/docs/291-…/designs/studio.md）；
 * 錄音檔照資料夾的固定位置直接讀。
 */

/** 會改出題資料夾的指令：都交給出題工具做，網站不自己改檔案 */
export type StudioCommand =
  | { kind: "retake"; id: string; slice: string }
  | { kind: "pick"; id: string; slice: string; take: number }
  | { kind: "bundle"; id: string }
  | { kind: "listen"; id: string }
  /** #327 整個角色換聲音：試聽一個聲音、換上。section：完整考卷換的是哪一段的題組（單一題組是 null） */
  | {
      kind: "audition" | "revoice";
      id: string;
      section: number | null;
      role: Role;
      voice: string;
    };

/** 指令跑完：ok 是結束碼 0；output 是出題工具印的訊息（失敗原因和終端機看到的一樣） */
export type CommandOutcome = { ok: boolean; output: string };

export type TakeAudio = { bytes: Uint8Array; contentType: "audio/wav" };

export interface QgWorkspace {
  /** 出題資料夾（results）的位置，找不到時顯示給管理員看 */
  readonly location: string;
  /** 位置存在而且是出題資料夾（有 sets/） */
  isReady(): Promise<boolean>;
  /** `studio <編號>`：一套的草稿、片段、檢查結果；沒有這一套是 null */
  view(id: string): Promise<unknown | null>;
  run(command: StudioCommand): Promise<CommandOutcome>;
  /** 用到這套題組的完整考卷編號（exams/<編號>/exam.json 的 sections，照編號排）；沒有是空陣列 */
  examsUsing(setId: string): Promise<string[]>;
  /** 工作資料夾裡的整段錄音（audio/full.mp3）；沒有是 null */
  setAudio(id: string): Promise<Uint8Array | null>;
  /** 一片的某一版錄音；沒有、或檔案不在出題資料夾和錄音快取裡，都是 null */
  takeAudio(id: string, slice: string, take: number): Promise<TakeAudio | null>;
  /** 一個聲音的試聽錄音（#327，audio/auditions/<聲音>.npy）；完整考卷的 voice 帶段（s2-<聲音>）。沒有是 null */
  auditionAudio(id: string, voice: string): Promise<TakeAudio | null>;
}
