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
  | { kind: "listen"; id: string };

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
  /** 工作資料夾裡的整段錄音（audio/full.mp3）；沒有是 null */
  setAudio(id: string): Promise<Uint8Array | null>;
  /** 一片的某一版錄音；沒有、或檔案不在出題資料夾和錄音快取裡，都是 null */
  takeAudio(id: string, slice: string, take: number): Promise<TakeAudio | null>;
  /** 打包成品（out/<編號>/ 或 out/exams/<編號>/ 的 set.json、audio.mp3）的位置；不齊是 null（#328） */
  bundleFiles(id: string): Promise<string[] | null>;
}

/**
 * 匯出的目的地（#328）：設定裡指定的資料夾，每次匯出在底下開一個新資料夾，一套一個子資料夾。
 * 位置字串只在這裡和 QgWorkspace 之間傳，用例不拼路徑。
 */
export interface SetExporter {
  /** 設定的目的資料夾，找不到時顯示給管理員看 */
  readonly location: string;
  /** 目的資料夾存在 */
  isReady(): Promise<boolean>;
  /** 在目的資料夾底下開一個新資料夾，回傳它的位置 */
  makeFolder(name: string): Promise<string>;
  /** 把檔案複製到 folder/sub/ */
  copy(files: string[], folder: string, sub: string): Promise<void>;
  /** 在 Finder 打開；不是 macOS、或打不開時回傳 false（檔案已經在了，只是沒開視窗） */
  reveal(folder: string): Promise<boolean>;
}
