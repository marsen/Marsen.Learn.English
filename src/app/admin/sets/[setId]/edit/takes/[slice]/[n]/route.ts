import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getStudioAudio } from "@/infrastructure/di/studioContainer";
import { audioResponse } from "@/app/lib/rangeResponse";

/** 一片的某一版錄音（wav）。只讀得到出題資料夾和錄音快取裡的檔案；兩道關卡沒過、找不到都是 404 */
export async function GET(
  request: Request,
  ctx: { params: Promise<{ setId: string; slice: string; n: string }> },
) {
  const { setId: id, slice, n } = await ctx.params;
  const take = /^\d+$/.test(n) ? Number(n) : 0;
  const audio = await getStudioAudio().take({
    actor: await getCurrentAccount(),
    id,
    slice,
    take,
  });
  if (!audio) return new Response("Not found", { status: 404 });
  return audioResponse(request, audio.bytes, {
    contentType: audio.contentType,
    noStore: true,
  });
}
