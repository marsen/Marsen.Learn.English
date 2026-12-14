import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { RichMsg } from "@/presentation/components/RichMsg";
import { DocumentTitle } from "@/presentation/components/DocumentTitle";
import { AccountSummary } from "@/presentation/components/AccountSummary";
import { AdminDashboard } from "@/presentation/components/dashboard/AdminDashboard";
import { StudentDashboard } from "@/presentation/components/dashboard/StudentDashboard";
import { TeacherDashboard } from "@/presentation/components/dashboard/TeacherDashboard";
import { TimeZoneCookie } from "@/presentation/components/TimeZoneCookie";
import { requireAccount } from "@/infrastructure/auth/currentAccount";
import { userTimeZone } from "@/infrastructure/i18n/timeZone";
import {
  getAdminDashboard,
  getNewExams,
  getStudentDashboard,
  getTeacherDashboard,
  getTrialExam,
} from "@/infrastructure/di/examSetContainer";
import { deleteExamSetAction, setExamAccessAction } from "@/app/actions/examSet";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("dashboard");
  return { title: t("title"), robots: { index: false } };
}

/**
 * 總覽：依角色顯示不同內容，優先序 老師 ＞ 管理員 ＞ 學生。
 * - 同時是老師和管理員的帳號兩塊都看得到（老師的在上面）
 * - 學生的總覽只給不是老師、管理員的帳號（老師也能考試，但總覽以審稿為主）
 */
export default async function DashboardPage() {
  const account = await requireAccount();
  const now = new Date();
  const timeZone = await userTimeZone();
  const [teacherView, adminView] = await Promise.all([
    getTeacherDashboard().execute({ actor: account, now, timeZone }),
    getAdminDashboard().execute({ actor: account, now }),
  ]);
  const studentView =
    teacherView || adminView
      ? null
      : await getStudentDashboard().execute({ actor: account });
  // 「新」標籤（#370）：總覽先跑完發放規則，再讀才看得到剛送的
  const fresh = studentView ? await getNewExams().execute({ actor: account }) : null;
  const both = teacherView && adminView;
  const noTrial = adminView && !(await getTrialExam().execute());
  return (
    <Page width="lg">
      <DocumentTitle id="dashboard.title" />
      <PageHeader title={<Msg id="dashboard.title" />} />
      {noTrial && (
        <Alert tone="error" className="mb-6">
          <RichMsg id="dashboard.noTrialWarning" />
        </Alert>
      )}
      {teacherView && (
        <>
          <TimeZoneCookie />
          {both && (
            <h2 className="mt-6 text-xl font-semibold">
              <Msg id="dashboard.reviewHeading" />
            </h2>
          )}
          <TeacherDashboard view={teacherView} now={now} />
        </>
      )}
      {adminView && (
        <div className={both ? "mt-16 border-t border-border pt-10" : "mt-6"}>
          {both && (
            <h2 className="mb-6 text-xl font-semibold">
              <Msg id="dashboard.manageHeading" />
            </h2>
          )}
          <AdminDashboard
            view={adminView}
            setAccessAction={setExamAccessAction}
            deleteAction={deleteExamSetAction}
          />
        </div>
      )}
      {studentView && (
        <StudentDashboard
          view={studentView}
          newSetIds={fresh?.exams.map((e) => e.setId)}
        />
      )}
      {!teacherView && !adminView && !studentView && (
        <div className="mt-6">
          <AccountSummary account={account} />
        </div>
      )}
    </Page>
  );
}
