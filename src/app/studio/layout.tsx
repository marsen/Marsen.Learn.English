import { AppShell } from "@/app/AppShell";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import { Alert } from "@/presentation/components/ui/Alert";
import { Msg } from "@/presentation/components/Msg";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { checkStudioAccess } from "@/infrastructure/di/studioContainer";
import { leaveIfDenied } from "./gate";

/**
 * 工作室（#291）底下每一頁都先過兩道關卡（story 04）：正式環境或沒設出題資料夾 → 404；
 * 不是管理員 → 跟其他管理頁一樣擋下。資料夾設了但找不到 → 只顯示找不到的位置，不顯示半套資料。
 */
export default async function StudioLayout({ children }: { children: React.ReactNode }) {
  const gate = await checkStudioAccess(await getCurrentAccount());
  leaveIfDenied(gate, "/studio");
  return (
    <AppShell>
      {!gate.ok && gate.reason === "missingFolder" ? (
        <Page>
          <PageHeader title={<Msg id="studio.title" />} />
          <Alert tone="error">
            <Msg id="studio.missingFolder" values={{ location: gate.location }} />
          </Alert>
        </Page>
      ) : (
        children
      )}
    </AppShell>
  );
}
