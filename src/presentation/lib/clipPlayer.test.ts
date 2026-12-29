import { beforeEach, describe, expect, it } from "vitest";
import { createClipPlayer, type AudioLike, type ClipState } from "./clipPlayer";

/** 假的 <audio>：時間、事件由測試推動。seek 在讀到長度前不算數（像 Safari），之後才照做 */
class FakeAudio implements AudioLike {
  static created: FakeAudio[] = [];
  /** 依序發生的事，用來檢查「先跳到句首、再播」 */
  log: string[] = [];
  preload: AudioLike["preload"] = "auto";
  paused = true;
  error: unknown = null;
  readyState = 0;
  plays: { reject: (e: unknown) => void }[] = [];
  private listeners = new Map<string, (() => void)[]>();
  private time = 0;
  private url = "";

  constructor() {
    FakeAudio.created.push(this);
  }
  get src() {
    return this.url;
  }
  set src(v: string) {
    this.log.push(`src ${v}`);
    this.url = v;
    this.time = 0;
    this.readyState = 0;
    this.error = null;
    this.paused = true;
  }
  get currentTime() {
    return this.time;
  }
  set currentTime(v: number) {
    this.log.push(`seek ${v}`);
    if (this.readyState > 0) this.time = v;
  }
  addEventListener(type: string, fn: () => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), fn]);
  }
  emit(type: string) {
    for (const fn of this.listeners.get(type) ?? []) fn();
  }
  play() {
    this.log.push("play");
    this.paused = false;
    return new Promise<void>((_, reject) => this.plays.push({ reject }));
  }
  pause() {
    this.log.push("pause");
    this.paused = true;
  }

  /** 讀到長度、出聲 */
  sound() {
    if (this.readyState < 1) {
      this.readyState = 1;
      this.emit("loadedmetadata");
    }
    this.readyState = 4;
    this.emit("playing");
  }
  /** 播到第幾秒 */
  reach(t: number) {
    this.time = t;
    this.emit("timeupdate");
  }
  fail() {
    this.error = { code: 4 };
    this.emit("error");
  }
}

const Q1 = { start: 10, end: 15 };
const Q2 = { start: 40, end: 44 };
const flush = () => new Promise<void>((r) => queueMicrotask(r));

let states: ClipState[];
let timers: { fn: () => void; ms: number; cleared: boolean }[];
const state = () => states.at(-1) ?? null;
const audio = () => FakeAudio.created[0];

function player() {
  return createClipPlayer({
    src: "/exam/result/a1/audio",
    createAudio: () => new FakeAudio(),
    onChange: (s) => states.push(s),
    setTimer: (fn, ms) => {
      timers.push({ fn, ms, cleared: false });
      return timers.length - 1;
    },
    clearTimer: (id) => {
      timers[id].cleared = true;
    },
  });
}

beforeEach(() => {
  FakeAudio.created = [];
  states = [];
  timers = [];
});

describe("只播那一句", () => {
  it("應該在第一次按才建立播放器，不預載", () => {
    const p = player();
    expect(FakeAudio.created).toHaveLength(0);
    p.toggle("q1", Q1);
    expect(audio().src).toBe("/exam/result/a1/audio");
    expect(audio().preload).toBe("none");
  });

  it("應該在按下的當下就跳到句首並播放（中間不等），還沒出聲是載入中", () => {
    player().toggle("q1", Q1);
    expect(audio().log.slice(-2)).toEqual(["seek 10", "play"]);
    expect(state()).toEqual({ key: "q1", status: "loading" });
  });

  it("應該在讀到長度後再跳一次句首（讀到之前跳不算數的瀏覽器）", () => {
    player().toggle("q1", Q1);
    expect(audio().currentTime).toBe(0);
    audio().sound();
    expect(audio().currentTime).toBe(10);
    expect(state()).toEqual({ key: "q1", status: "playing" });
  });

  it("應該播到句尾就停，按鈕變回原樣", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().reach(14.5);
    expect(audio().paused).toBe(false);
    audio().reach(15.1);
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();
  });

  it("應該在快到句尾時用計時器收尾，不等下一次 timeupdate", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().reach(14.5);
    expect(timers).toHaveLength(0);
    audio().reach(14.8);
    expect(timers).toHaveLength(1);
    expect(timers[0].ms).toBeCloseTo(200, 0);
    // 計時到了但錄音卡住還沒到句尾：再等，不會提早切掉
    timers[0].fn();
    expect(audio().paused).toBe(false);
    expect(timers).toHaveLength(2);
    audio().currentTime = 15;
    timers[1].fn();
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();
  });

  it("應該在錄音本身先播完時也變回原樣", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().emit("ended");
    expect(state()).toBeNull();
  });
});

describe("重複按、換題", () => {
  it("應該播放中再按同一題就停；停了再按從句首重播，用同一個播放器", () => {
    const p = player();
    p.toggle("q1", Q1);
    audio().sound();
    audio().reach(12);
    p.toggle("q1", Q1);
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();

    p.toggle("q1", Q1);
    expect(audio().currentTime).toBe(10);
    expect(audio().paused).toBe(false);
    audio().sound();
    audio().reach(15);
    p.toggle("q1", Q1);
    expect(audio().currentTime).toBe(10);
    expect(FakeAudio.created).toHaveLength(1);
    expect(audio().log.filter((x) => x.startsWith("src"))).toHaveLength(1);
  });

  it("應該載入中再按同一題就取消", () => {
    const p = player();
    p.toggle("q1", Q1);
    p.toggle("q1", Q1);
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();
  });

  it("應該按另一題時前一題停，改播新的那句", () => {
    const p = player();
    p.toggle("q1", Q1);
    audio().sound();
    audio().reach(14.8);
    p.toggle("q2", Q2);
    expect(audio().log.slice(-3)).toEqual(["pause", "seek 40", "play"]);
    expect(state()).toEqual({ key: "q2", status: "loading" });
    // 前一題的收尾計時器不能停到這一題
    expect(timers[0].cleared).toBe(true);
    audio().emit("pause"); // 換題時的 pause 事件晚一步才到
    audio().sound();
    audio().reach(42);
    expect(state()).toEqual({ key: "q2", status: "playing" });
    audio().reach(44);
    expect(state()).toBeNull();
  });

  it("應該不把換題造成的 AbortError 當失敗", async () => {
    const p = player();
    p.toggle("q1", Q1);
    p.toggle("q2", Q2);
    audio().plays[0].reject(new DOMException("interrupted", "AbortError"));
    await flush();
    expect(state()).toEqual({ key: "q2", status: "loading" });
    audio().plays[1].reject(new DOMException("interrupted", "AbortError"));
    await flush();
    expect(state()).toEqual({ key: "q2", status: "loading" });
  });
});

describe("被外面停掉、離開", () => {
  it("應該在系統停掉錄音時（拔耳機、來電）變回原樣", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().paused = true;
    audio().emit("pause");
    expect(state()).toBeNull();
  });

  it("應該不讓系統的播放鍵接著播後面的錄音", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().reach(15);
    void audio().play();
    audio().emit("playing");
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();
  });

  it("應該能從外面停（切只看錯題、離開頁面），沒在播時什麼都不做", () => {
    const p = player();
    p.stop();
    expect(FakeAudio.created).toHaveLength(0);
    p.toggle("q1", Q1);
    audio().sound();
    p.stop();
    expect(audio().paused).toBe(true);
    expect(state()).toBeNull();
  });
});

describe("讀不到", () => {
  it("應該第一次就讀不到時顯示失敗、不自己重試；再按會重新拿", () => {
    const p = player();
    p.toggle("q1", Q1);
    audio().fail();
    expect(state()).toEqual({ key: "q1", status: "failed" });
    expect(audio().plays).toHaveLength(1);

    p.toggle("q1", Q1);
    expect(audio().log.slice(-3)).toEqual([
      "src /exam/result/a1/audio",
      "seek 10",
      "play",
    ]);
    audio().sound();
    expect(state()).toEqual({ key: "q1", status: "playing" });
  });

  it("應該失敗後按別題時，訊息跟著清掉", () => {
    const p = player();
    p.toggle("q1", Q1);
    audio().fail();
    p.toggle("q2", Q2);
    expect(state()).toEqual({ key: "q2", status: "loading" });
  });

  it("應該載入成功過又出錯（網址過期）時自動重拿一次，從斷掉的地方接著播", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().reach(12.5);
    audio().fail();
    expect(audio().log.slice(-3)).toEqual([
      "src /exam/result/a1/audio",
      "seek 12.5",
      "play",
    ]);
    expect(state()).toEqual({ key: "q1", status: "loading" });
    audio().sound();
    expect(audio().currentTime).toBe(12.5);
    expect(state()).toEqual({ key: "q1", status: "playing" });
  });

  it("應該重拿一次還是不行就顯示失敗，不一直重試", () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().fail();
    audio().fail();
    expect(state()).toEqual({ key: "q1", status: "failed" });
    expect(audio().plays).toHaveLength(2);
  });

  it("應該沒在播時斷線不顯示失敗，下次按才重新拿", () => {
    const p = player();
    p.toggle("q1", Q1);
    audio().sound();
    audio().reach(15);
    audio().fail();
    expect(state()).toBeNull();
    p.toggle("q1", Q1);
    expect(audio().log.filter((x) => x.startsWith("src"))).toHaveLength(2);
  });

  it("應該瀏覽器不給播（不是讀不到）時也顯示失敗", async () => {
    player().toggle("q1", Q1);
    audio().plays[0].reject(new DOMException("blocked", "NotAllowedError"));
    await flush();
    expect(state()).toEqual({ key: "q1", status: "failed" });
  });

  it("應該讀不到時 play() 的拒絕和 error 事件只算一次", async () => {
    player().toggle("q1", Q1);
    audio().sound();
    audio().error = { code: 4 };
    audio().plays[0].reject(new DOMException("no source", "NotSupportedError"));
    await flush();
    expect(state()).toEqual({ key: "q1", status: "playing" });
    audio().fail();
    expect(state()).toEqual({ key: "q1", status: "loading" });
  });
});
