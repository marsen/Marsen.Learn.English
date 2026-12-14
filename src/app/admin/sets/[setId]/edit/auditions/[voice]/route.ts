import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getStudioAudio } from "@/infrastructure/di/studioContainer";
import { audioResponse } from "@/app/lib/rangeResponse";

/** 一個聲音的試聽錄音（#327，wav）：完整考卷的聲音帶段（s2-<聲音>）。兩道關卡沒過、找不到都是 404 */
export async function GET(
  request: Request,
  ctx: { params: Promise<{ setId: string; voice: string }> },
) {
  const { setId: id, voice } = await ctx.params;
  const audio = await getStudioAudio().audition({
    actor: await getCurrentAccount(),
    id,
    voice,
  });
  if (!audio) return new Response("Not found", { status: 404 });
  return audioResponse(request, audio.bytes, {
    contentType: audio.contentType,
    noStore: true,
  });
}
