import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import type { AccountListing } from "@/application/account/manageAccounts";
import { AccountManager } from "./AccountManager";

describe("AccountManager 擁有的考卷", () => {
  it("應該照註冊、每週、滿分、受邀、邀請朋友、試考、原有的順序列出各來源幾份", () => {
    const listing: AccountListing = {
      account: {
        id: "a1",
        email: "a1@x.test",
        roles: ["student"],
        createdAt: new Date("2026-12-01T00:00:00Z"),
      },
      holdings: {
        total: 9,
        bySource: {
          legacy: 1,
          trial: 1,
          invite: 2,
          invited: 1,
          perfect: 1,
          weekly: 2,
          signup: 1,
        },
        exams: [],
      },
    };
    const html = renderToString(
      <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="UTC">
        <AccountManager
          accounts={[listing]}
          selfId="x"
          setRoles={async () => ({})}
          addAccount={async () => ({})}
        />
      </NextIntlClientProvider>,
    );
    const at = [
      "註冊送",
      "每週送",
      "滿分送",
      "受邀註冊送",
      "邀請朋友送",
      "試考帶入",
      "原有考卷",
    ].map((s) => html.indexOf(s));
    expect(at.every((i) => i >= 0)).toBe(true);
    expect(at).toEqual([...at].sort((a, b) => a - b));
  });
});
