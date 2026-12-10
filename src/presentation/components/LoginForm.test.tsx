import { describe, it, expect } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../messages/zh-TW.json";
import { LoginForm } from "./LoginForm";

const noop = async () => ({});

describe("LoginForm", () => {
  it("同一頁兩個表單（成績頁上下的註冊框）：email 欄位 id 不重複，label 各自對到自己的欄位", () => {
    const html = renderToString(
      <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="Asia/Taipei">
        <LoginForm requestCode={noop} verifyCode={noop} />
        <LoginForm requestCode={noop} verifyCode={noop} />
      </NextIntlClientProvider>,
    );
    const ids = [...html.matchAll(/<input[^>]*id="([^"]+)"/g)].map((m) => m[1]);
    const fors = [...html.matchAll(/<label for="([^"]+)"/g)].map((m) => m[1]);
    expect(ids).toHaveLength(2);
    expect(new Set(ids).size).toBe(2);
    expect(fors).toEqual(ids);
  });
});
