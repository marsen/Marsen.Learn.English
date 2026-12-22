import { headers } from "next/headers";
import { isEmbeddedBrowser } from "@/domain/auth/embeddedBrowser";
import { env } from "@/infrastructure/config/env";
import { startGoogleLoginAction } from "@/app/actions/googleLogin";

/**
 * 這個請求要不要顯示「用 Google 繼續」：要就回按下去執行的 action，不要回 undefined。
 * 沒設金鑰、在 App 內建瀏覽器裡（Google 不准）就不顯示。登入頁和成績頁都用這個判斷。
 */
export async function googleStart(): Promise<typeof startGoogleLoginAction | undefined> {
  if (!env.googleLogin) return undefined;
  if (isEmbeddedBrowser((await headers()).get("user-agent"))) return undefined;
  return startGoogleLoginAction;
}
