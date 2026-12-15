import { AppSidebar } from "@/presentation/components/shell/AppSidebar";
import { GuestBar } from "@/presentation/components/shell/GuestBar";
import { DesktopTopBar } from "@/presentation/components/shell/DesktopTopBar";
import { navItemsFor } from "@/presentation/lib/navigation";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { logoutAction } from "@/app/actions/auth";
import { NewExamsProvider } from "@/presentation/components/shell/NewExamsBell";
import { loadNewExamsAction, markNewExamsSeenAction } from "@/app/actions/newExams";
import { FeedbackLink } from "@/presentation/components/FeedbackLink";
import { env } from "@/infrastructure/config/env";

/**
 * 每個角色的頁面最下面都放意見回饋連結（#278 第 5 步，連到 Google 表單，網站不做問卷）；
 * 全站同一份表單（FEEDBACK_FORM_URL），沒設就不放
 */
function FeedbackFooter() {
  if (!env.feedbackFormUrl) return null;
  return (
    <footer className="mt-auto py-6 text-center max-md:py-3 text-sm text-muted-foreground">
      <FeedbackLink href={env.feedbackFormUrl} />
    </footer>
  );
}

/**
 * 登入後的版面：左邊側邊欄＋右邊內容；路人只有上方列。學生的頂列多一個新考卷通知（#370）。
 * 內容最下面是意見回饋連結（FeedbackFooter），用這個外框的頁面（總覽、審稿、考試、成績、管理…）都有。
 * --shell-top：黏在頂端的元件要讓出多高。手機的頂列（路人、登入後）和電腦登入後的 DesktopTopBar 都是 h-14 且黏頂；
 * 手機考試中（專注模式）頂列藏起來、電腦路人的上方列不黏，都是 0。
 */
export async function AppShell({ children }: { children: React.ReactNode }) {
  const account = await getCurrentAccount();
  if (!account) {
    return (
      <>
        <GuestBar />
        <div className="flex flex-1 flex-col max-md:[--shell-top:--spacing(14)] max-md:exam-focus:[--shell-top:0px]">
          {children}
          <FeedbackFooter />
        </div>
      </>
    );
  }
  const shell = (
    <div className="flex min-h-screen flex-1 flex-col md:flex-row [--shell-top:--spacing(14)] max-md:exam-focus:[--shell-top:0px]">
      <AppSidebar
        items={navItemsFor(account.roles)}
        email={account.email}
        roles={account.roles}
        logout={logoutAction}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <DesktopTopBar />
        {children}
        <FeedbackFooter />
      </div>
    </div>
  );
  // 新考卷通知（#370）：只有學生會拿到發放規則送的考卷，其他角色不放鈴鐺
  if (!account.roles.includes("student")) return shell;
  return (
    <NewExamsProvider load={loadNewExamsAction} markSeen={markNewExamsSeenAction}>
      {shell}
    </NewExamsProvider>
  );
}
