import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { audioRequester } from "@/infrastructure/auth/audioRequester";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { getAttemptAudio } from "@/infrastructure/di/examSetContainer";
import { audioSourceResponse } from "@/app/lib/rangeResponse";

/**
 * 考試用的錄音：憑作答拿（?attempt=<作答 id>，#345）。只給自己還在考的那一場（沒交卷、期限內），
 * 不看題組現在能不能考：開始後下架或刪除照樣聽得完。不能聽一律 404。
 */
export async function GET(request: Request, ctx: { params: Promise<{ setId: string }> }) {
  const { setId } = await ctx.params;
  const attemptId = new URL(request.url).searchParams.get("attempt");
  if (!attemptId) return new Response("Not found", { status: 404 });
  const actor = await getCurrentAccount();
  const source = await getAttemptAudio().execute({
    actor,
    guestId: actor ? null : await readGuestId(),
    setId,
    attemptId,
    requester: await audioRequester(actor),
  });
  if (!source) return new Response("Not found", { status: 404 });
  return audioSourceResponse(request, source);
}
