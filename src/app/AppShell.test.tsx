import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../messages/zh-TW.json";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";

const m = vi.hoisted(() => ({
  account: null as Account | null,
  env: { feedbackFormUrl: undefined as string | undefined },
}));
vi.mock("next/navigation", () => ({
  usePathname: () => "/zh-TW/exam",
  useRouter: () => ({}),
}));
vi.mock("@/infrastructure/config/env", () => ({ env: m.env }));
vi.mock("@/infrastructure/auth/currentAccount", () => ({
  getCurrentAccount: async () => m.account,
}));
vi.mock("@/app/actions/auth", () => ({ logoutAction: async () => {} }));
vi.mock("@/app/actions/newExams", () => ({
  loadNewExamsAction: async () => ({ exams: [], unseen: 0 }),
  markNewExamsSeenAction: async () => {},
}));

import { AppShell } from "./AppShell";

async function footer(roles: Role[] | null) {
  m.account = roles && {
    id: "a1",
    email: "someone@x.test",
    roles,
    createdAt: new Date(0),
  };
  const html = renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      {await AppShell({ children: <main>內容</main> })}
    </NextIntlClientProvider>,
  );
  expect(html.indexOf("<footer")).toBeGreaterThan(html.indexOf("內容"));
  return html.slice(html.indexOf("<footer"), html.indexOf("</footer>"));
}

beforeEach(() => {
  m.env.feedbackFormUrl = undefined;
});

const WHO: [string, Role[] | null][] = [
  ["路人", null],
  ["學生", ["student"]],
  ["老師", ["teacher"]],
  ["管理員", ["admin"]],
];

describe.each(WHO)("AppShell 的頁尾（%s）", (_, roles) => {
  it("沒設意見回饋表單時，也應該有開新分頁的隱私權政策連結", async () => {
    const html = await footer(roles);
    expect(html).toMatch(
      /<a href="\/privacy" target="_blank" rel="noopener"[^>]*>隱私權政策<\/a>/,
    );
    expect(html).not.toContain(messages.common.feedback);
  });

  it("有設意見回饋表單時，兩個連結都應該有", async () => {
    m.env.feedbackFormUrl = "https://forms.example/x";
    const html = await footer(roles);
    expect(html).toContain('href="https://forms.example/x"');
    expect(html).toContain('href="/privacy"');
  });

  it("手機考試中應該多留空白，不被固定的底部列蓋住", async () => {
    expect(await footer(roles)).toContain("max-md:exam-focus:pb-24");
  });
});
