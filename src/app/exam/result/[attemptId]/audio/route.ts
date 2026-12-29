import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { audioRequester } from "@/infrastructure/auth/audioRequester";
import { readGuestId } from "@/infrastructure/auth/guestKey";
import { getResultAudio } from "@/infrastructure/di/examSetContainer";
import { audioSourceResponse } from "@/app/lib/rangeResponse";

/** 成績頁聽答案那句的錄音（#410）：只給看得到正解的人自己已交卷的那一場。不能聽一律 404，不分原因 */
export async function GET(
  request: Request,
  ctx: { params: Promise<{ attemptId: string }> },
) {
  const { attemptId } = await ctx.params;
  const actor = await getCurrentAccount();
  const source = await getResultAudio().execute({
    actor,
    guestId: actor ? null : await readGuestId(),
    attemptId,
    requester: await audioRequester(actor),
  });
  if (!source) return new Response("Not found", { status: 404 });
  return audioSourceResponse(request, source);
}
