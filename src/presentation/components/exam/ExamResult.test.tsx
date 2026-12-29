import { beforeEach, describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";
import type {
  AttemptResultView,
  QuestionResultView,
} from "@/application/exam/examResult";

/** 「只看錯題」是 useState：測試裡直接決定它的值（node 環境沒辦法按按鈕） */
const mode = vi.hoisted(() => ({ wrongOnly: false }));
vi.mock("react", async (importOriginal) => {
  const react = await importOriginal<typeof import("react")>();
  return { ...react, useState: () => [mode.wrongOnly, () => {}] };
});
/** 聽答案那句的播放器：測試直接決定狀態（播放規則在 lib/clipPlayer.test.ts） */
const line = vi.hoisted(() => ({
  state: null as { key: string; status: "loading" | "playing" | "failed" } | null,
  toggle: vi.fn(),
  stop: vi.fn(),
  src: "",
}));
vi.mock("./useClipPlayer", () => ({
  useClipPlayer: (src: string) => {
    line.src = src;
    return line;
  },
}));
/** 畫出來的按鈕：拿得到 onClick，才能在 node 環境按 */
const buttons = vi.hoisted(() => [] as { label: string; click: () => void }[]);
vi.mock("@/presentation/components/ui/Button", async (importOriginal) => {
  const mod =
    await importOriginal<typeof import("@/presentation/components/ui/Button")>();
  return {
    ...mod,
    Button: (props: Parameters<typeof mod.Button>[0]) => {
      buttons.push({
        label: props["aria-label"] ?? String(props.children),
        click: props.onClick as unknown as () => void,
      });
      return mod.Button(props);
    },
  };
});
vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, values?: Record<string, unknown>) =>
    values ? `${key}${JSON.stringify(values)}` : key,
}));

const { ExamResult } = await import("./ExamResult");

function q(number: number, correct: boolean, section: number | null): QuestionResultView {
  return {
    questionId: `q${number}`,
    number,
    given: "",
    expected: null,
    accepted: [],
    correct,
    prompt: null,
    section,
    evidence: null,
  };
}

const full: AttemptResultView = {
  attemptId: "a1",
  setId: "s1",
  title: "T",
  submittedAt: new Date("2026-12-01T00:00:00Z"),
  score: 2,
  total: 3,
  answerKeyVisible: false,
  results: [q(1, true, 1), q(2, false, 1), q(3, true, 2)],
  sections: [
    { section: 1, correct: 1, total: 2 },
    { section: 2, correct: 1, total: 1 },
  ],
  band: null,
};

function render(
  result: AttemptResultView,
  opts: { wrongOnly?: boolean; guest?: boolean } = {},
) {
  mode.wrongOnly = opts.wrongOnly ?? false;
  buttons.length = 0;
  return renderToString(<ExamResult result={result} guest={opts.guest} />);
}

describe("ExamResult 跳段", () => {
  it("完整考卷：各段分數是連到該段的連結，段落有對應的錨點", () => {
    const html = render(full);
    expect(html).toMatch(/<nav[^>]*class="sticky top-\(--shell-top,0px\)/);
    expect(html).toContain('href="#section-1"');
    expect(html).toContain('href="#section-2"');
    expect(html).toMatch(/<section id="section-1" class="[^"]*scroll-mt-/);
  });

  it("單段考卷不顯示跳段", () => {
    const html = render({
      ...full,
      sections: [],
      results: full.results.map((r) => ({ ...r, section: null })),
    });
    expect(html).not.toContain("result.jumpToSection");
    expect(html).not.toContain("#section-");
  });
});

describe("ExamResult 只看錯題", () => {
  it("有錯題：顯示切換，寫出錯幾題；每段寫錯題數或這段全對", () => {
    const html = render(full);
    expect(html).toContain("result.showWrong{&quot;n&quot;:1}");
    expect(html).toContain("result.sectionWrong{&quot;n&quot;:1}");
    expect(html).toContain("result.sectionAllCorrect");
    expect(html.match(/<li/g)?.length).toBeGreaterThanOrEqual(3);
  });

  it("全部答對：不顯示切換", () => {
    const html = render({
      ...full,
      results: full.results.map((r) => ({ ...r, correct: true })),
    });
    expect(html).not.toContain("result.showWrong");
  });

  it("只看錯題：只列錯的題，全對的段留著標題寫這段全對", () => {
    const html = render(full, { wrongOnly: true });
    expect(html).toContain("result.questionNumber{&quot;n&quot;:2}");
    expect(html).not.toContain("result.questionNumber{&quot;n&quot;:1}");
    expect(html).not.toContain("result.questionNumber{&quot;n&quot;:3}");
    expect(html).toMatch(/<section id="section-2"[^>]*>.*result\.sectionAllCorrect/);
  });

  it("路人只看錯題：列表上方有一句連到頁尾註冊框的提示；會員沒有", () => {
    expect(render(full, { wrongOnly: true, guest: true })).toContain('href="#signup"');
    expect(render(full, { wrongOnly: true, guest: false })).not.toContain(
      'href="#signup"',
    );
    expect(render(full, { wrongOnly: false, guest: true })).not.toContain(
      'href="#signup"',
    );
  });
});

describe("ExamResult 聽答案那句（#410）", () => {
  const clip = { start: 3, end: 7 };
  const withEvidence = (
    r: QuestionResultView,
    c: typeof clip | null = clip,
  ): QuestionResultView => ({
    ...r,
    expected: "37",
    evidence: { speaker: "A", text: "It is 37.", quote: "37", clip: c },
  });
  /** 會員看的：第 1、3 題對，第 2 題錯，都有答案那句 */
  const member: AttemptResultView = {
    ...full,
    answerKeyVisible: true,
    results: full.results.map((r) => withEvidence(r)),
  };
  const label = (n: number, action: string) =>
    `result.lineAria${JSON.stringify({ n, action })}`;
  const lineButtons = () => buttons.filter((b) => b.label.startsWith("result.lineAria"));

  beforeEach(() => {
    line.state = null;
    vi.clearAllMocks();
  });

  it("答對、答錯的題目都有按鈕，手機至少 44px 高；錄音憑這次作答拿", () => {
    const html = render(member);
    expect(lineButtons().map((b) => b.label)).toEqual(
      [1, 2, 3].map((n) => label(n, "result.playLine")),
    );
    expect(
      html.match(/<button[^>]*max-md:min-h-11[^>]*aria-label="result\.lineAria/g),
    ).toHaveLength(3);
    expect(line.src).toBe("/exam/result/a1/audio");
  });

  it("按下去播自己那一句", () => {
    render(member);
    lineButtons()[1].click();
    expect(line.toggle).toHaveBeenCalledExactlyOnceWith("q2", clip);
  });

  it("沒有時間資料的題目不顯示按鈕，逐字稿照樣有", () => {
    const html = render({
      ...member,
      results: member.results.map((r) => (r.number === 2 ? withEvidence(r, null) : r)),
    });
    expect(lineButtons()).toHaveLength(2);
    expect(html.match(/result\.transcript/g)).toHaveLength(3);
  });

  it("路人（沒有依據）沒有按鈕", () => {
    expect(render(full, { guest: true })).not.toContain("result.playLine");
    expect(lineButtons()).toHaveLength(0);
  });

  it.each([
    ["loading", "common.loading"],
    ["playing", "result.stopLine"],
  ] as const)("只有正在播的那一題變樣子（%s）", (status, action) => {
    line.state = { key: "q2", status };
    render(member);
    expect(lineButtons().map((b) => b.label)).toEqual([
      label(1, "result.playLine"),
      label(2, action),
      label(3, "result.playLine"),
    ]);
  });

  it("讀不到：只有那一題寫原因，按鈕變回可以再按", () => {
    line.state = { key: "q2", status: "failed" };
    const html = render(member);
    expect(html.match(/result\.lineFailed/g)).toHaveLength(1);
    expect(html).toMatch(/role="alert"[^>]*>result\.lineFailed/);
    expect(lineButtons()[1].label).toBe(label(2, "result.playLine"));
  });

  it("切「只看錯題」：正在播的那張會消失就停，還看得到就繼續", () => {
    const showWrong = () => {
      render(member);
      buttons.find((b) => b.label.startsWith("result.showWrong"))!.click();
    };
    line.state = { key: "q1", status: "playing" };
    showWrong();
    expect(line.stop).toHaveBeenCalledOnce();

    line.stop.mockClear();
    line.state = { key: "q2", status: "playing" };
    showWrong();
    line.state = null;
    showWrong();
    expect(line.stop).not.toHaveBeenCalled();
  });
});
