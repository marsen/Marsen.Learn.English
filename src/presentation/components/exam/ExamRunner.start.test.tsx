import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import type { ReactElement, ReactNode } from "react";
import type { StartExamResult } from "@/application/exam/examResult";

/**
 * 測試環境沒有瀏覽器（node）：把 React 的 hook 換成最小的版本，直接呼叫元件拿到畫面樹，
 * 找到「開始考試」按鈕的 onClick 來按。按兩下之間不重畫，正好是手機上連按、伺服器還沒回來的情況（#361）
 */
const hooks = vi.hoisted(() => ({ slots: [] as unknown[], i: 0 }));

vi.mock("react", async (importOriginal) => {
  const react = await importOriginal<typeof import("react")>();
  const slot = <T,>(init: () => T): [number, T] => {
    const i = hooks.i++;
    if (!(i in hooks.slots)) hooks.slots[i] = init();
    return [i, hooks.slots[i] as T];
  };
  return {
    ...react,
    useState: <T,>(init: T) => {
      const [i, value] = slot(() => init);
      return [value, (v: T) => (hooks.slots[i] = v)];
    },
    useRef: <T,>(init: T) => slot(() => ({ current: init }))[1],
    useEffect: () => {},
    // 沒有 LocaleProvider：網址的語言是 null，連結原樣（#360）
    useContext: () => null,
    useCallback: <T,>(fn: T) => fn,
    useSyncExternalStore: <T,>(_s: unknown, _c: unknown, server: () => T) => server(),
  };
});

vi.mock("next-intl", () => {
  const t = Object.assign((key: string) => key, { rich: (key: string) => key });
  return { useTranslations: () => t };
});

const { ExamRunner } = await import("./ExamRunner");
const { Button } = await import("@/presentation/components/ui/Button");

const sheet = {
  attemptId: "a1",
  setId: "s1",
  title: "Test",
  paper: { sections: [] },
  fullPaper: null,
  timing: { totalSeconds: 60, events: [] },
} as unknown as Extract<StartExamResult, { ok: true }>["sheet"];

type Props = Parameters<typeof ExamRunner>[0];

/** 畫一次（hook 照呼叫順序對回上次的值），回傳開始按鈕的 props */
function render(props: Props) {
  hooks.i = 0;
  const tree = ExamRunner(props) as ReactElement;
  const find = (node: ReactNode): ReactElement<Record<string, unknown>> | null => {
    if (!node || typeof node !== "object") return null;
    if (Array.isArray(node)) {
      for (const n of node) {
        const hit = find(n);
        if (hit) return hit;
      }
      return null;
    }
    const el = node as ReactElement<{ children?: ReactNode }>;
    if (el.type === Button) return el as ReactElement<Record<string, unknown>>;
    return find(el.props?.children);
  };
  const button = find(tree);
  if (!button) throw new Error("找不到開始按鈕");
  return button.props as {
    onClick: () => Promise<void>;
    disabled?: boolean;
    children: ReactNode;
  };
}

class FakeAudio {
  static created = 0;
  constructor(public src: string) {
    FakeAudio.created += 1;
  }
  addEventListener() {}
  play() {
    return Promise.resolve();
  }
  pause() {}
}

function setup(start: Props["start"]): Props {
  return {
    setId: "s1",
    title: "Test",
    canStart: true,
    overview: { minutes: 1, questions: 1, sections: 1 },
    audioUrl: "/audio/s1",
    start,
    submit: vi.fn(),
  };
}

beforeEach(() => {
  hooks.slots = [];
  FakeAudio.created = 0;
  vi.stubGlobal("Audio", FakeAudio);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ExamRunner 開始考試", () => {
  it("應該在連按兩下時只呼叫一次 start、只建一個錄音", async () => {
    const start = vi.fn(async (): Promise<StartExamResult> => ({ ok: true, sheet }));
    const props = setup(start);
    const button = render(props);

    await Promise.all([button.onClick(), button.onClick()]);

    expect(start).toHaveBeenCalledTimes(1);
    expect(FakeAudio.created).toBe(1);
  });

  it("應該在按下後、伺服器回來前，讓按鈕不能按並顯示處理中", () => {
    const start = vi.fn(() => new Promise<StartExamResult>(() => {}));
    const props = setup(start);

    const before = render(props);
    expect(before.disabled).toBe(false);
    expect(before.children).toBe("start");

    void before.onClick();
    const after = render(props);
    expect(after.disabled).toBe(true);
    expect(after.children).toBe("starting");
  });

  it("應該在開始失敗（例如網路斷掉）後恢復成能再按", async () => {
    const start = vi
      .fn<() => Promise<StartExamResult>>()
      .mockRejectedValueOnce(new Error("network"))
      .mockResolvedValueOnce({ ok: true, sheet });
    const props = setup(start);

    await expect(render(props).onClick()).rejects.toThrow("network");
    const again = render(props);
    expect(again.disabled).toBe(false);
    expect(again.children).toBe("start");

    await again.onClick();
    expect(start).toHaveBeenCalledTimes(2);
    expect(FakeAudio.created).toBe(1);
  });
});
