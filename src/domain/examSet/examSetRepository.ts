import type { DeletedExamSet, ExamAccess, ExamSet, ExamSetPrivate } from "./examSet";
import type { ExamSetFilter, ExamSetSummary } from "./examSetFilter";
import type { ReviewRecord, TeacherReview } from "./review";

/**
 * 題組儲存的 port。
 * 已刪除的題組（#345 刪除標記）：一般查詢（exists、list、listSummaries、findById、findPublic）一律看不到；
 * 只有「作答已經存在」的流程用 findForAttempt／findManyForAttempts 讀得到（開始考了就一定考得完）。
 */
export interface ExamSetRepository {
  /** 有沒有這套（不含已刪除的） */
  exists(setId: string): Promise<boolean>;
  /** 這個編號用過沒（含已刪除的）：編號就是 id，用過就不能再上傳 */
  idTaken(setId: string): Promise<boolean>;
  /** 公開部分與私密部分一起存 */
  save(set: ExamSet, secret: ExamSetPrivate): Promise<void>;
  /** 新上傳的在前面（不含已刪除的） */
  list(): Promise<ExamSet[]>;
  /** 後台清單用：只帶清單欄位、照條件過濾，新上傳的在前面（不含已刪除的） */
  listSummaries(filter: ExamSetFilter): Promise<ExamSetSummary[]>;
  /** 已刪除的題組（管理員唯讀清單），刪除時間新的在前 */
  listDeleted(): Promise<DeletedExamSet[]>;
  /** 不含已刪除的 */
  findById(setId: string): Promise<ExamSet | null>;
  /** 作答用（交卷、結算、成績、錄音、考試紀錄）：含已刪除的。只能在「作答已經存在」時呼叫 */
  findForAttempt(setId: string): Promise<ExamSet | null>;
  /** 同 findForAttempt，一次查多套（考試紀錄、學生總覽）；找不到的不回 */
  findManyForAttempts(setIds: string[]): Promise<ExamSet[]>;
  /** 私密部分（含已刪除的題組；只有伺服器讀，呼叫端都先拿過題組） */
  findPrivate(setId: string): Promise<ExamSetPrivate | null>;
  findReview(setId: string): Promise<TeacherReview | null>;
  /** 存審稿、記一筆審稿紀錄，並同步更新題組狀態（同一個交易） */
  saveReview(review: TeacherReview): Promise<void>;
  /**
   * 設定開放對象和下架時間（#364，由 listing.ts 的 unlistedAtAfter 算好）；
   * 設成 public 時，原本 public 的全部改成 members（同一個交易），全站只留一張公開
   */
  setAccess(setId: string, access: ExamAccess, unlistedAt: Date | null): Promise<void>;
  /**
   * 同編號覆蓋（#364）：題組、私密部分整套換掉，目前的審稿意見清掉（審稿紀錄保留）。
   * 只有在「還是下架、下架時間跟 expectedUnlistedAt 一樣、沒有刪除」時才寫入（檢查完到寫入之間被上架又下架就不寫）；
   * 有寫入回 true
   */
  replace(
    set: ExamSet,
    secret: ExamSetPrivate,
    expectedUnlistedAt: Date | null,
  ): Promise<boolean>;
  /** 目前公開的那張（免費試卷，不含已刪除的）；資料裡若有多張，取最新上傳的 */
  findPublic(): Promise<ExamSet | null>;
  /**
   * 刪除＝標記刪除時間，同時改成下架（回滾到舊版程式時也不會被考）。
   * 資料列、私密部分、審稿都留著，已開始的作答照樣考得完
   */
  markDeleted(setId: string, at: Date): Promise<void>;
  /** 某位老師從 since 之後審了幾套（依審稿紀錄；同一套審好幾次只算一套） */
  countReviewsBy(reviewerId: string, since: Date): Promise<number>;
  /** [from, to) 之間的審稿紀錄，新的在前 */
  listReviewRecords(from: Date, to: Date): Promise<ReviewRecord[]>;
}
