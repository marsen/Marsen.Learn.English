import { selectedTake, type Slice } from "./slice";

/**
 * 語速（每分鐘幾個英文字）。觸發案例：s1-tour-0002 的 s1-t1 每分鐘 112 字，比同一位說話者的其他句慢很多。
 * 門檻由出題工具的設定檔（qgen.toml [studio]）給，不寫死在這裡。
 */
export type PaceSettings = {
  /** 少於幾個字的片段太短，語速不準：標「不計」 */
  minWords: number;
  /** 比同一位說話者的中位數快或慢超過幾成就標出來（0.2＝兩成） */
  tolerance: number;
};

export type Pace = {
  words: number;
  /** 每分鐘幾字；太短不計、沒有長度就是 null */
  wpm: number | null;
  /** 這位說話者的中位數；比不出來（句子太少）是 null */
  speakerMedian: number | null;
  /** 比自己其他句明顯慢、快 */
  flag: "slow" | "fast" | null;
};

/** 同一位說話者至少要有幾句算得出語速，才拿中位數來比（只有一兩句時中位數就是它自己） */
export const MIN_SAMPLES = 3;

export function wordCount(text: string): number {
  return text.match(/[A-Za-z0-9]+(?:['’][A-Za-z]+)*/g)?.length ?? 0;
}

function median(xs: number[]): number {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 === 1 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** 每一片的語速：只算對話（拼字、旁白不算），長度用選定那一版的秒數，沒有就用起訖 */
export function paceOf(
  slices: readonly Slice[],
  settings: PaceSettings,
): Map<string, Pace> {
  const base = new Map<string, { words: number; wpm: number | null; speaker: string }>();
  for (const s of slices) {
    if (s.gone || s.kind !== "say") continue;
    const words = wordCount(s.text);
    const seconds = selectedTake(s)?.seconds ?? s.end - s.start;
    const wpm =
      words >= settings.minWords && seconds > 0
        ? Math.round((words / seconds) * 60)
        : null;
    // 完整考卷四段的 A、B 是不同的人：分段比
    base.set(s.id, { words, wpm, speaker: `${s.section ?? 0}|${s.speaker}` });
  }
  const bySpeaker = new Map<string, number[]>();
  for (const b of base.values())
    if (b.wpm !== null)
      bySpeaker.set(b.speaker, [...(bySpeaker.get(b.speaker) ?? []), b.wpm]);
  const medians = new Map(
    [...bySpeaker].map(([k, xs]) => [k, xs.length >= MIN_SAMPLES ? median(xs) : null]),
  );
  return new Map(
    [...base].map(([id, b]) => {
      const m = medians.get(b.speaker) ?? null;
      const flag =
        b.wpm === null || m === null
          ? null
          : b.wpm < m * (1 - settings.tolerance)
            ? "slow"
            : b.wpm > m * (1 + settings.tolerance)
              ? "fast"
              : null;
      return [id, { words: b.words, wpm: b.wpm, speakerMedian: m, flag }];
    }),
  );
}
