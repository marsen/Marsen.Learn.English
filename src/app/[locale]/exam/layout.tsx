import { AppShell } from "@/app/AppShell";
import { FeedbackLink } from "@/presentation/components/FeedbackLink";
import { env } from "@/infrastructure/config/env";

/** 考試相關頁（題組列表、考卷、成績、紀錄）最下面放意見回饋連結；沒設表單網址就不放 */
export default function ExamLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell>
      {children}
      {env.feedbackFormUrl && (
        <footer className="py-6 text-center max-md:py-3 text-sm text-muted-foreground">
          <FeedbackLink href={env.feedbackFormUrl} />
        </footer>
      )}
    </AppShell>
  );
}
