"use server";

import type { NewExamsView } from "@/application/collection/newExams";
import { getCurrentAccount } from "@/infrastructure/auth/currentAccount";
import { getNewExams, markNewExamsSeen } from "@/infrastructure/di/examSetContainer";

/** 一次最多記幾份（註冊送幾份＋每週一份，正常遠少於這個） */
const MAX_SET_IDS = 100;

/**
 * 頂列的新考卷通知（#370）：瀏覽器端換頁時來拿，頁面（考卷清單、總覽）跑完發放規則後才讀得到剛送的。
 * 沒登入回空的。
 */
export async function loadNewExamsAction(): Promise<NewExamsView> {
  const actor = await getCurrentAccount();
  if (!actor) return { exams: [], unseenSetIds: [] };
  return getNewExams().execute({ actor });
}

/** 點開通知面板：記下看過了（只動自己帳號的擁有；格式不對就不做） */
export async function markNewExamsSeenAction(setIds: string[]): Promise<void> {
  const actor = await getCurrentAccount();
  if (!actor) return;
  if (
    !Array.isArray(setIds) ||
    setIds.length > MAX_SET_IDS ||
    !setIds.every((id) => typeof id === "string")
  )
    return;
  await markNewExamsSeen().execute({ actor, setIds });
}
