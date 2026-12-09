import { describe, it, expect, vi } from "vitest";
import { renderToString } from "react-dom/server";
import { NextIntlClientProvider } from "next-intl";
import messages from "../../../../messages/zh-TW.json";
import { navItemsFor } from "@/presentation/lib/navigation";
import { AppSidebar } from "./AppSidebar";

vi.mock("next/navigation", () => ({ usePathname: () => "/exam" }));

/** 登入後的外框要登入才看得到，手機版的排法用伺服器端畫出來的 HTML 驗 */
function render() {
  const html = renderToString(
    <NextIntlClientProvider locale="zh-TW" messages={messages} timeZone="Asia/Taipei">
      <AppSidebar
        items={navItemsFor(["student"])}
        email="student@example.com"
        roles={["student"]}
        logout={async () => {}}
      />
    </NextIntlClientProvider>,
  );
  // 手機版是 aside（電腦）後面那一塊
  const mobile = html.slice(html.indexOf("</aside>"));
  return { html, mobile };
}

describe("AppSidebar 手機版", () => {
  it("應該在選單裡先列導覽，帳號和登出放最下面", () => {
    const { mobile } = render();
    const nav = mobile.indexOf('href="/exam"');
    const email = mobile.indexOf("student@example.com");
    const logout = mobile.indexOf(messages.nav.logout);
    expect(nav).toBeGreaterThan(-1);
    expect(email).toBeGreaterThan(nav);
    expect(logout).toBeGreaterThan(email);
  });

  it("應該在選單關著時把選單藏起來", () => {
    const { mobile } = render();
    expect(mobile).toMatch(/<div hidden="" class="border-t/);
  });

  it("應該讓選單項目和登出在手機高 44px（py-3），電腦維持 py-2", () => {
    const { mobile } = render();
    const navLink = mobile.match(/<a href="\/exam"[^>]*class="([^"]*)"/)?.[1] ?? "";
    expect(navLink.split(" ")).toEqual(expect.arrayContaining(["py-3", "md:py-2"]));
    const logoutButton = mobile.match(/<button type="submit" class="([^"]*)"/)?.[1] ?? "";
    expect(logoutButton.split(" ")).toEqual(expect.arrayContaining(["py-3", "md:py-2"]));
  });

  it("應該讓手機頂列的品牌連結和選單鈕至少 44px", () => {
    const { mobile } = render();
    expect(mobile).toMatch(/<a href="\/" class="[^"]*min-h-11/);
    expect(mobile).toMatch(/<button type="button"[^>]*class="[^"]*h-11 w-11/);
  });

  it("應該只在手機加品牌連結的最小高度，電腦側邊欄的品牌高度不變", () => {
    const { html } = render();
    const desktop = html.slice(0, html.indexOf("</aside>"));
    const brand = desktop.match(/<a href="\/" class="([^"]*)"/)?.[1] ?? "";
    expect(brand.split(" ")).toContain("max-md:min-h-11");
    expect(brand.split(" ")).not.toContain("min-h-11");
  });
});
