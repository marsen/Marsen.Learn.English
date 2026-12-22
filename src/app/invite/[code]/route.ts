import { redirect } from "next/navigation";
import { isInviteCode } from "@/domain/invite/inviteCode";
import { clearInviteCookie, setInviteCookie } from "@/infrastructure/auth/inviteCookie";
import { localePath } from "@/infrastructure/i18n/localePath";

/**
 * 邀請連結（#354）：GET /invite/<碼>。網址不帶語言，導到訪客語言的登入頁。
 * 只看格式，不查也不寫資料庫；有沒有效由登入頁、記邀請時重查。
 * 格式錯就清掉之前的碼：以最後點的那條為準，不退回前一條。
 * 導向的網址寫死，不收 next／redirect 這種參數。invite=1 只讓登入頁知道是從連結來的（顯示用）。
 */
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ code: string }> },
) {
  const { code } = await params;
  if (isInviteCode(code)) await setInviteCookie(code);
  else await clearInviteCookie();
  redirect(await localePath("/login?invite=1"));
}
