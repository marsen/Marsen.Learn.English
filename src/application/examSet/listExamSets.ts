import type { Account } from "@/domain/account/account";
import { can } from "@/domain/account/permission";
import {
  isExamAccess,
  isExamSetStatus,
  type DeletedExamSet,
} from "@/domain/examSet/examSet";
import { isAiVerdict } from "@/domain/examSet/bundle";
import type { ExamSetFilter, ExamSetSummary } from "@/domain/examSet/examSetFilter";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import {
  listingStateOf,
  minutesUntilOverwritable,
  type ListingState,
} from "@/domain/examSet/listing";

/** 網址上的過濾參數（?status=&ai=&access=&q=），原樣傳進來 */
export type ExamSetFilterQuery = {
  status?: string;
  ai?: string;
  access?: string;
  q?: string;
};

const MAX_KEYWORD = 100;

/** 網址參數 → 過濾條件；不認得的值當作沒給 */
export function parseExamSetFilter(query: ExamSetFilterQuery): ExamSetFilter {
  const keyword = query.q?.trim().slice(0, MAX_KEYWORD);
  return {
    ...(query.status && isExamSetStatus(query.status) && { status: query.status }),
    ...(isAiVerdict(query.ai) && { aiVerdict: query.ai }),
    ...(isExamAccess(query.access) && { access: query.access }),
    ...(keyword && { keyword }),
  };
}

/**
 * 清單的一列：多帶上下架狀態（#364），在伺服器用現在時間算好，畫面不用自己算。
 * overwriteInMinutes：下架中還要幾分鐘才能同編號覆蓋；不是下架中是 null
 */
export type ExamSetListRow = ExamSetSummary & {
  listing: ListingState;
  overwriteInMinutes: number | null;
};

export type ExamSetListView = { filter: ExamSetFilter; sets: ExamSetListRow[] };

/** 後台題組清單：上傳題目或審稿的人才看得到。 */
export class ListExamSets {
  constructor(
    private readonly sets: ExamSetRepository,
    /** 下架後多久才能同編號覆蓋（#364，SET_UNLIST_WAIT_SECONDS） */
    private readonly unlistWaitMs: number,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async execute(input: {
    actor: Account;
    query?: ExamSetFilterQuery;
  }): Promise<ExamSetListView | null> {
    const allowed =
      can(input.actor.roles, "uploadSets") || can(input.actor.roles, "reviewSets");
    if (!allowed) return null;
    const filter = parseExamSetFilter(input.query ?? {});
    const now = this.now();
    const rows = await this.sets.listSummaries(filter);
    return {
      filter,
      sets: rows.map((s) => ({
        ...s,
        listing: listingStateOf(s, now, this.unlistWaitMs),
        overwriteInMinutes: minutesUntilOverwritable(s, now, this.unlistWaitMs),
      })),
    };
  }
}

/**
 * 已刪除的題組（#345）：只有管理員（上傳題目的權限）看得到，唯讀，不能復原、不能考。
 * 沒有權限回 null。
 */
export class ListDeletedExamSets {
  constructor(private readonly sets: ExamSetRepository) {}

  async execute(input: { actor: Account }): Promise<DeletedExamSet[] | null> {
    if (!can(input.actor.roles, "uploadSets")) return null;
    return this.sets.listDeleted();
  }
}
