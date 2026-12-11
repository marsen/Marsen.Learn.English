import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { ExamPaper } from "./ExamPaper";

function inputClasses() {
  const html = renderToString(
    <ExamPaper
      paper={{
        title: "Tour Booking Form",
        instruction: null,
        sections: [
          {
            title: null,
            style: "list",
            rows: [
              {
                label: "Transport",
                inline: false,
                parts: [{ kind: "blank", questionId: "q1", number: 1 }],
              },
            ],
          },
        ],
      }}
      answers={{}}
      onChange={() => {}}
      disabled={false}
      highlight={null}
    />,
  );
  return (html.match(/<input[^>]*class="([^"]*)"/)?.[1] ?? "").split(" ");
}

describe("ExamPaper 填空輸入框", () => {
  it("應該在手機高 40px（max-md:h-10），好點", () => {
    expect(inputClasses()).toContain("max-md:h-10");
  });

  it("應該不在電腦加高度，電腦外觀不變", () => {
    expect(inputClasses()).not.toContain("h-10");
  });
});
