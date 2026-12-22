import { AppShell } from "@/app/AppShell";

/** 考試相關頁（題組列表、考卷、成績、紀錄）；意見回饋、隱私權政策連結由 AppShell 放（每個角色的頁面都有） */
export default function ExamLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
