import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getStudioAudio } from "@/infrastructure/di/studioContainer";
import { audioResponse } from "@/app/lib/rangeResponse";

/** 工作室的整段錄音（工作資料夾的 audio/full.mp3）。兩道關卡沒過、找不到都是 404；重錄後會變，不快取 */
export async function GET(request: Request, ctx: { params: Promise<{ setId: string }> }) {
  const { setId: id } = await ctx.params;
  const bytes = await getStudioAudio().full({ actor: await getCurrentAccount(), id });
  if (!bytes) return new Response("Not found", { status: 404 });
  return audioResponse(request, bytes, { noStore: true });
}
