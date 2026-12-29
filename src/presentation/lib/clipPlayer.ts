import type { AudioClip } from "@/application/exam/examResult";

/** 正在處理哪一題：載入中（還沒出聲）、播放中、讀不到。都沒有是 null */
export type ClipState = { key: string; status: "loading" | "playing" | "failed" } | null;

/** 用到的 <audio> 功能（測試時換成假的） */
export type AudioLike = Pick<
  HTMLAudioElement,
  "currentTime" | "preload" | "readyState" | "src" | "pause" | "play"
> & {
  readonly paused: boolean;
  readonly error: unknown;
  addEventListener(type: string, listener: () => void): void;
};

export type ClipPlayer = {
  /** 按下某一題：正在載入或播放就停；不然從句首播，別題會停 */
  toggle(key: string, clip: AudioClip): void;
  stop(): void;
};

/** timeupdate 大約 0.25 秒一次：剩不到這麼多秒就改用計時器收尾，才不會念到下一句 */
const TAIL_SECONDS = 0.3;
/** 計時到了錄音卻還沒到句尾（卡住）：隔這麼久再看一次 */
const MIN_TAIL_MS = 20;

/**
 * 成績頁聽答案那句（#410）：整頁一個播放器，一次只播一題的那一句，到句尾就停。
 * - 第一次按才建立、不預載；之後都用同一個，已經下載的不用重拿
 * - 跳到句首和 play() 要在按下的當下做完，中間不能等（iOS Safari 只准使用者按的當下播）
 * - 讀不到：第一次就讀不到就顯示失敗，再按才重拿；載入成功過才出錯（網址過期）自動重拿一次
 */
export function createClipPlayer({
  src,
  createAudio = () => new Audio(),
  onChange,
  setTimer = (fn, ms) => window.setTimeout(fn, ms),
  clearTimer = (id) => window.clearTimeout(id),
}: {
  src: string;
  createAudio?: () => AudioLike;
  onChange: (state: ClipState) => void;
  setTimer?: (fn: () => void, ms: number) => number;
  clearTimer?: (id: number) => void;
}): ClipPlayer {
  let audio: AudioLike | null = null;
  /** 正在載入或播放的那一題；from＝要從哪裡播（通常是句首） */
  let active: { key: string; clip: AudioClip; from: number; retried: boolean } | null =
    null;
  /** 這次拿到的錄音載入成功過 */
  let loaded = false;
  /** 出過錯，下次播要重新拿 */
  let broken = false;
  let tail: number | null = null;

  const clearTail = () => {
    if (tail !== null) clearTimer(tail);
    tail = null;
  };

  const finish = (state: ClipState) => {
    active = null;
    clearTail();
    audio?.pause();
    onChange(state);
  };

  /** 到句尾就停；快到了就用計時器等 */
  const checkEnd = () => {
    if (!audio || !active) return;
    const left = active.clip.end - audio.currentTime;
    if (left <= 0) return finish(null);
    if (left >= TAIL_SECONDS || tail !== null) return;
    tail = setTimer(
      () => {
        tail = null;
        checkEnd();
      },
      Math.max(left * 1000, MIN_TAIL_MS),
    );
  };

  const load = (a: AudioLike) => {
    loaded = false;
    broken = false;
    a.src = src;
  };

  const start = (a: AudioLike) => {
    if (!active) return;
    const mine = active;
    a.currentTime = mine.from;
    onChange({ key: mine.key, status: "loading" });
    a.play().catch((e: unknown) => {
      // 換題、停止造成的中斷不是失敗；讀不到由 error 事件處理
      if (active !== mine || a.error) return;
      if (e instanceof Error && e.name === "AbortError") return;
      finish({ key: mine.key, status: "failed" });
    });
  };

  const create = () => {
    const a = createAudio();
    a.preload = "none";
    a.addEventListener("loadedmetadata", () => {
      loaded = true;
      // 讀到長度之前設的時間，有的瀏覽器不算數：再設一次
      if (active) a.currentTime = active.from;
    });
    a.addEventListener("playing", () => {
      // 沒有要播的題目卻響了：系統的播放鍵（耳機、鎖定畫面），不能接著播後面的錄音
      if (!active) return a.pause();
      onChange({ key: active.key, status: "playing" });
    });
    a.addEventListener("timeupdate", checkEnd);
    a.addEventListener("ended", () => {
      if (active) finish(null);
    });
    a.addEventListener("pause", () => {
      // 系統停掉的（拔耳機、來電）；換題時自己停的那次，事件到的時候已經又在播了
      if (active && a.paused) finish(null);
    });
    a.addEventListener("error", () => {
      const again = loaded;
      broken = true;
      if (!active) return;
      if (!again || active.retried) return finish({ key: active.key, status: "failed" });
      clearTail();
      active = {
        ...active,
        from: Math.max(active.from, a.currentTime),
        retried: true,
      };
      load(a);
      start(a);
    });
    load(a);
    return a;
  };

  return {
    toggle(key, clip) {
      if (active?.key === key) return finish(null);
      clearTail();
      audio ??= create();
      audio.pause();
      if (broken) load(audio);
      active = { key, clip, from: clip.start, retried: false };
      start(audio);
    },
    stop() {
      if (audio) finish(null);
    },
  };
}
