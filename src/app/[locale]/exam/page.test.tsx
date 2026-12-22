import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { env } from "@/infrastructure/config/env";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";

const m = vi.hoisted(() => ({
  actor: null as Account | null,
  invites: null as InMemoryInviteRepository | null,
}));
vi.mock("next/navigation", () => ({ usePathname: () => "/zh-TW/exam" }));
vi.mock("@/infrastructure/auth/currentAccount", () => ({
  getCurrentAccount: async () => m.actor,
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  listAvailableExams: () => ({ execute: async () => [] }),
  getNewExams: () => ({ execute: async () => ({ exams: [] }) }),
}));
vi.mock("@/infrastructure/di/inviteContainer", async () => {
  const { GetMyInviteCode } = await import("@/application/invite/getMyInviteCode");
  const { CryptoSecretTokens } = await import("@/infrastructure/auth/cryptoSecretTokens");
  return {
    getMyInviteCode: () => new GetMyInviteCode(m.invites!, new CryptoSecretTokens()),
  };
});

import ExamListPage from "./page";

async function render(roles: Role[] | null) {
  m.actor = roles && {
    id: "a1",
    email: "secret-name@x.test",
    roles,
    createdAt: new Date(0),
  };
  return renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
      {await ExamListPage()}
    </NextIntlClientProvider>,
  );
}

/** 頁面上的邀請連結（網站網址看設定，CI 和本機不一樣）；沒有就 undefined */
const linkIn = (html: string) => {
  const start = html.indexOf(new URL("/invite/", env.siteUrl).toString());
  return start < 0 ? undefined : html.slice(start).match(/^[^<"\s]+/)?.[0];
};

beforeEach(() => {
  m.invites = new InMemoryInviteRepository();
});

describe("考卷清單頁的邀請區塊（#354）", () => {
  it.each([[["student"]], [["admin", "teacher", "student"]]] as Role[][][])(
    "應該讓有學生角色的帳號（%j）在標題下、清單上方看到自己的連結，再看是同一條",
    async (roles) => {
      const html = await render(roles);
      const link = linkIn(html);
      expect(link).toMatch(/\/invite\/[A-Za-z0-9_-]{12}$/);
      expect(html.indexOf(messages.examList.title)).toBeLessThan(html.indexOf(link!));
      expect(html.indexOf(link!)).toBeLessThan(html.indexOf(messages.examList.empty));
      expect(html).toContain(`你最多可以拿 ${env.inviteGrantMax} 份。`);
      expect(linkIn(await render(roles))).toBe(link);
    },
  );

  it.each([null, ["teacher"], ["admin"], ["admin", "teacher"]] as (Role[] | null)[])(
    "應該不給 %j 看，也不產生碼",
    async (roles) => {
      const html = await render(roles);
      expect(html).not.toContain("/invite/");
      expect(html).not.toContain(messages.inviteCard.title);
      expect(await m.invites!.activeCodeOf("a1")).toBeNull();
    },
  );
});
