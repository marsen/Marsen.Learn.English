import { AppShell } from "@/app/AppShell";

/** 隱私權政策（#392）：跟考試頁用同一個外框，登入前後都看得到 */
export default function PrivacyLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
