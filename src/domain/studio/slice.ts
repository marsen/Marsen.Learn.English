/**
 * 錄音片段（#291 錄音像樂高）：一句一片，每片有好幾個版本，記得選哪一版。
 * 資料來自出題工具的 audio/takes.json（generator/docs/291-…/designs/design.md）。
 */

/** say＝對話（演講）的一句；spell＝拼字；announce＝旁白播報 */
export type SliceKind = "say" | "spell" | "announce";

export type Take = {
  /** 第幾版（從 1 開始） */
  n: number;
  seed: number | null;
  seconds: number | null;
  /** 錄音檢查（Whisper 聽一次）：true 通過、false 沒過、null 沒有紀錄 */
  ok: boolean | null;
  why: string | null;
  score: number | null;
  heard: string | null;
  at: string | null;
  /** 文字或聲音改之前錄的（key 跟片段現在的不一樣）：不能再選 */
  outdated: boolean;
  /** 錄音檔還在（快取被清掉就不在了） */
  audio: boolean;
};

export type Slice = {
  /** 編號：輪編號-序號（t4-1）或旁白 id-序號（intro-1） */
  id: string;
  /** 屬於逐字稿的哪一輪；旁白是 null */
  turn: string | null;
  kind: SliceKind;
  speaker: string;
  voice: string;
  engine: string;
  text: string;
  start: number;
  end: number;
  /** 超過 230 字的單句（整句念，沒有切開） */
  long: boolean;
  /** 逐字稿改過後不見了的舊片段（版本留著） */
  gone: boolean;
  selected: number;
  takes: Take[];
  /** 完整考卷裡是第幾段（編號、輪有 s{段}- 前綴）；單一題組是 null */
  section: number | null;
};

/** 不能重錄的原因；可以就是 null（第一版：旁白、Kokoro 的聲音都不支援，Marsen 2026-12-05） */
export type RetakeBlock = "announce" | "kokoro" | "gone";

export function retakeBlock(s: Slice): RetakeBlock | null {
  if (s.gone) return "gone";
  if (s.kind === "announce") return "announce";
  if (s.engine === "kokoro") return "kokoro";
  return null;
}

/** 不能選這一版的原因；可以就是 null */
export type PickBlock = "noTake" | "selected" | "outdated" | "noAudio";

export function pickBlock(s: Slice, n: number): PickBlock | null {
  const take = s.takes.find((t) => t.n === n);
  if (!take) return "noTake";
  if (s.selected === n) return "selected";
  if (take.outdated) return "outdated";
  if (!take.audio) return "noAudio";
  return null;
}

/** 現在選定的那一版 */
export function selectedTake(s: Slice): Take | null {
  return s.takes.find((t) => t.n === s.selected) ?? null;
}

/** 完整考卷的片段編號（s2-t3-1）拆成段和題組裡的編號（t3-1）；不是這種寫法是 null */
export function examSliceOf(id: string): { section: number; slice: string } | null {
  const m = /^s([1-4])-(.+)$/.exec(id);
  return m ? { section: Number(m[1]), slice: m[2] } : null;
}

/** 片段編號、題組編號的寫法：小寫英數和 -（也擋掉 ../ 這類路徑） */
export function isStudioId(id: string): boolean {
  return /^[a-z0-9][a-z0-9-]{0,79}$/.test(id);
}

/** 錄音正在播的那一片（播放秒數落在起訖之間）；沒有就是 null */
export function sliceAt(slices: readonly Slice[], seconds: number): string | null {
  return slices.find((s) => !s.gone && seconds >= s.start && seconds < s.end)?.id ?? null;
}
