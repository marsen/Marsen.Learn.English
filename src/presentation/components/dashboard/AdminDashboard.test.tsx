import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import type { AdminDashboardView } from "@/application/dashboard/adminDashboard";
import type { ExamSet } from "@/domain/examSet/examSet";
import { AdminDashboard } from "./AdminDashboard";

const set: ExamSet = {
  setId: "s1-demo",
  title: "示範",
  topic: "t",
  questionCount: 40,
  paper: { sections: [] },
  timing: { events: [] } as unknown as ExamSet["timing"],
  audioKey: "k",
  aiVerdict: "pass",
  schemaMinor: 0,
  status: "rejected",
  access: "unlisted",
  uploadedBy: "u",
  uploadedAt: new Date(0),
  deletedAt: null,
  unlistedAt: null,
};
const reviewed = { set, feedback: "f", reviewerEmail: null, reviewedAt: new Date(0) };

const render = (view: Partial<AdminDashboardView>) =>
  renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      <AdminDashboard
        view={{
          counts: { pending: 0, readyToList: 0, rejected: 0, listed: 0, public: 0 },
          activity: { started: 0, submitted: 0, registered: 0, returning: 0 },
          readyToList: [],
          rejected: [],
          listedReviewed: [],
          ...view,
        }}
        setAccessAction={async () => {}}
        deleteAction={async () => {}}
      />
    </NextIntlClientProvider>,
  );
const { listedHeading } = messages.adminDashboard;

describe("AdminDashboard", () => {
  it("退回卡片的整段意見寫 Section 1，不寫 s1", () => {
    const html = render({
      rejected: [
        { ...reviewed, comment: null, notes: [{ target: "s1", text: "用詞怪" }] },
      ],
    });
    expect(html).toContain("Section 1：用詞怪");
  });

  it("有已上架的回饋才出現那一區", () => {
    expect(render({})).not.toContain(listedHeading);
    const html = render({
      listedReviewed: [
        { ...reviewed, set: { ...set, status: "approved", access: "members" } },
      ],
    });
    expect(html).toContain(listedHeading);
    expect(html).toContain("s1-demo");
  });
});
