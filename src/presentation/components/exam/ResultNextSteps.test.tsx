import { describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string, values?: Record<string, unknown>) =>
    values ? `${key}${JSON.stringify(values)}` : key,
}));
/** 登入表單本身另有測試；這裡只看成績頁傳給它的「註冊後回哪裡」 */
vi.mock("@/presentation/components/LoginForm", () => ({
  LoginForm: ({ redirectTo, google }: { redirectTo?: string; google?: object }) => (
    <i data-redirect={redirectTo ?? ""} data-google={google ? "yes" : "no"} />
  ),
}));

const { ResultNextSteps, ResultSignup } = await import("./ResultNextSteps");
const { nextStepsFor } = await import("@/presentation/lib/resultView");

const noop = async () => ({});

function render(guest: boolean, canRetake: boolean, wrong = 3) {
  return renderToString(
    <ResultNextSteps
      steps={nextStepsFor({ guest, canRetake })}
      setId="set-1"
      attemptId="att-1"
      wrong={wrong}
      requestCode={noop}
      verifyCode={noop}
    />,
  );
}

describe("ResultNextSteps 路人", () => {
  it("頁尾有註冊框（講錯的 N 題），註冊後回到這份成績；有回考卷清單，沒有再考一次", () => {
    const html = render(true, true);
    expect(html).toContain('id="signup"');
    expect(html).toContain("result.signupWrongTitle{&quot;n&quot;:3}");
    expect(html).toContain('data-redirect="/exam/result/att-1"');
    expect(html).toContain('href="/exam"');
    expect(html).toContain("result.backToExamList");
    expect(html).not.toContain("result.retake");
    expect(html).not.toContain('href="/exam/history"');
  });

  it("全對的路人：註冊框用一般標題", () => {
    expect(render(true, false, 0)).toContain("result.signupTitle");
  });
});

describe("ResultNextSteps 會員", () => {
  it("還考得到：再考一次、考試紀錄、考卷清單；沒有註冊框", () => {
    const html = render(false, true);
    expect(html).toContain('href="/exam/set-1"');
    expect(html).toContain('href="/exam/history"');
    expect(html).toContain("result.examList");
    expect(html).not.toContain("data-redirect");
  });

  it("考不到了：不放再考一次", () => {
    const html = render(false, false);
    expect(html).not.toContain('href="/exam/set-1"');
    expect(html).toContain('href="/exam/history"');
  });
});

describe("ResultSignup", () => {
  it("上方的註冊框也帶 redirectTo 回這份成績", () => {
    const html = renderToString(
      <ResultSignup attemptId="att-9" requestCode={noop} verifyCode={noop} />,
    );
    expect(html).toContain("result.signupTitle");
    expect(html).toContain('data-redirect="/exam/result/att-9"');
  });
});

describe("註冊框的「用 Google 繼續」（#386）", () => {
  const both = (google?: { start: () => Promise<void> }) =>
    renderToString(
      <>
        <ResultSignup
          attemptId="att-1"
          requestCode={noop}
          verifyCode={noop}
          google={google}
        />
        <ResultNextSteps
          steps={nextStepsFor({ guest: true, canRetake: false })}
          setId="set-1"
          attemptId="att-1"
          wrong={1}
          requestCode={noop}
          verifyCode={noop}
          google={google}
        />
      </>,
    ).match(/data-google="\w+"/g);

  it("有設金鑰時上下兩個框都有，沒設時都沒有", () => {
    expect(both({ start: async () => {} })).toEqual([
      'data-google="yes"',
      'data-google="yes"',
    ]);
    expect(both()).toEqual(['data-google="no"', 'data-google="no"']);
  });
});
