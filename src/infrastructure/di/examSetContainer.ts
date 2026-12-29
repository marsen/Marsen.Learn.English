import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import type { AudioStorage, RateLimiter } from "@/application/examSet/ports";
import { InMemoryRateLimiter } from "@/infrastructure/limits/inMemoryRateLimiter";
import { GetTeacherDashboard } from "@/application/dashboard/teacherDashboard";
import { GetAdminDashboard } from "@/application/dashboard/adminDashboard";
import { DeleteExamSets } from "@/application/examSet/deleteExamSets";
import { CountSetAttempts } from "@/application/examSet/countSetAttempts";
import { getAccountRepository } from "@/infrastructure/di/authContainer";
import { getInviteRepository } from "./inviteContainer";
import { GetReviewLog } from "@/application/dashboard/reviewLog";
import { GetStudentDashboard } from "@/application/dashboard/studentDashboard";
import { GrantHoldings } from "@/application/collection/grantHoldings";
import { GetNewExams, MarkNewExamsSeen } from "@/application/collection/newExams";
import { RewardFirstPerfect } from "@/application/collection/rewardFirstPerfect";
import { PerfectGrantNotice } from "@/application/collection/perfectGrantNotice";
import { ClaimGuestAttempts } from "@/application/exam/claimGuestAttempts";
import { GetAttemptAudio } from "@/application/exam/getAttemptAudio";
import { GetAttemptResult } from "@/application/exam/getAttemptResult";
import { GetResultAudio } from "@/application/exam/getResultAudio";
import { SettleAttemptOnView } from "@/application/exam/settleAttemptOnView";
import { SettleOverdueAttempts } from "@/application/exam/settleOverdueAttempts";
import { GetTrialExam } from "@/application/exam/getTrialExam";
import { ListAvailableExams } from "@/application/exam/listAvailableExams";
import { OpenExam } from "@/application/exam/openExam";
import { ListMyAttempts } from "@/application/exam/listMyAttempts";
import { StartExam } from "@/application/exam/startExam";
import { SubmitExam } from "@/application/exam/submitExam";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { GetExamSetAudio } from "@/application/examSet/getExamSetAudio";
import { GetExamSetForReview } from "@/application/examSet/getExamSetForReview";
import { ListDeletedExamSets, ListExamSets } from "@/application/examSet/listExamSets";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { env } from "@/infrastructure/config/env";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { DrizzleAttemptRepository } from "@/infrastructure/persistence/drizzleAttemptRepository";
import { DrizzleExamSetRepository } from "@/infrastructure/persistence/drizzleExamSetRepository";
import { DrizzleHoldingRepository } from "@/infrastructure/persistence/drizzleHoldingRepository";
import { LocalAudioStorage } from "@/infrastructure/storage/localAudioStorage";
import { R2AudioStorage } from "@/infrastructure/storage/r2AudioStorage";
import { CdnAudioStorage } from "@/infrastructure/storage/cdnAudioStorage";

/**
 * Composition Root（題組、考試）。
 * - 資料一律存在資料庫（Drizzle + Neon），本機也一樣
 * - 錄音：有 R2 設定 → Cloudflare R2（再有 AUDIO_CDN_BASE → 經各地節點送出）；沒有 → AUDIO_LOCAL_DIR 本機資料夾；都沒有就啟動失敗
 * 物件放在模組裡，改程式熱更新時跟著換新。
 */
type Container = {
  sets: ExamSetRepository;
  attempts: AttemptRepository;
  holdings: HoldingRepository;
  grants: GrantHoldings;
  storage: AudioStorage;
  limiter: RateLimiter;
};

function buildStorage(): AudioStorage {
  if (env.r2) {
    const r2 = new R2AudioStorage(env.r2);
    return env.audioCdn
      ? new CdnAudioStorage(r2, env.audioCdn.base, env.audioCdn.secret)
      : r2;
  }
  if (env.audioLocalDir) return new LocalAudioStorage(env.audioLocalDir);
  throw new Error(
    "[env] 沒有設定音檔儲存空間：要設 R2_*（正式環境）或 AUDIO_LOCAL_DIR（本機）",
  );
}

let built: Container | undefined;

function container(): Container {
  if (built) return built;
  const holdings = new DrizzleHoldingRepository();
  return (built = {
    sets: new DrizzleExamSetRepository(),
    attempts: new DrizzleAttemptRepository(),
    holdings,
    grants: new GrantHoldings(
      holdings,
      { signupCount: env.signupGrantCount, inviteMax: env.inviteGrantMax },
      getInviteRepository(),
    ),
    storage: buildStorage(),
    limiter: new InMemoryRateLimiter(),
  });
}

export function uploadExamSet(): UploadExamSet {
  const c = container();
  return new UploadExamSet(
    c.sets,
    c.attempts,
    c.storage,
    new NodeSha256(),
    env.setUnlistWaitMs,
  );
}

export function listExamSets(): ListExamSets {
  return new ListExamSets(container().sets, env.setUnlistWaitMs);
}

export function listDeletedExamSets(): ListDeletedExamSets {
  return new ListDeletedExamSets(container().sets);
}

export function getExamSetForReview(): GetExamSetForReview {
  return new GetExamSetForReview(container().sets);
}

export function reviewExamSet(): ReviewExamSet {
  return new ReviewExamSet(container().sets);
}

export function getExamSetAudio(): GetExamSetAudio {
  const c = container();
  return new GetExamSetAudio(c.sets, c.storage, c.limiter);
}

export function getAttemptAudio(): GetAttemptAudio {
  const c = container();
  return new GetAttemptAudio(c.sets, c.attempts, c.storage, c.limiter);
}

export function setExamAccess(): SetExamAccess {
  return new SetExamAccess(container().sets);
}

export function listAvailableExams(): ListAvailableExams {
  const c = container();
  return new ListAvailableExams(c.sets, c.attempts, c.holdings, c.grants);
}

export function openExam(): OpenExam {
  const c = container();
  return new OpenExam(c.sets, c.attempts, c.holdings);
}

export function getTrialExam(): GetTrialExam {
  return new GetTrialExam(container().sets);
}

export function startExam(): StartExam {
  const c = container();
  return new StartExam(c.sets, c.attempts, c.holdings);
}

export function submitExam(): SubmitExam {
  const c = container();
  // 交卷那一刻判定第一次全對送 1 份（#381）
  return new SubmitExam(
    c.sets,
    c.attempts,
    undefined,
    new RewardFirstPerfect(c.sets, c.attempts, c.grants),
  );
}

export function getAttemptResult(): GetAttemptResult {
  const c = container();
  return new GetAttemptResult(c.sets, c.attempts);
}

/** 成績頁聽答案那句的錄音（#410） */
export function getResultAudio(): GetResultAudio {
  const c = container();
  return new GetResultAudio(c.sets, c.attempts, c.storage, c.limiter);
}

export function settleAttemptOnView(): SettleAttemptOnView {
  const c = container();
  return new SettleAttemptOnView(c.sets, c.attempts);
}

/** 成績頁看這筆作答交卷時有沒有換到滿分送（#381，只讀） */
export function perfectGrantNotice(): PerfectGrantNotice {
  const c = container();
  return new PerfectGrantNotice(c.attempts, c.holdings);
}

export function settleOverdueAttempts(): SettleOverdueAttempts {
  const c = container();
  return new SettleOverdueAttempts(c.sets, c.attempts);
}

export function claimGuestAttempts(): ClaimGuestAttempts {
  const c = container();
  return new ClaimGuestAttempts(c.attempts, c.holdings);
}

export function listMyAttempts(): ListMyAttempts {
  const c = container();
  return new ListMyAttempts(c.sets, c.attempts);
}

export function getTeacherDashboard(): GetTeacherDashboard {
  return new GetTeacherDashboard(container().sets);
}

export function getAdminDashboard(): GetAdminDashboard {
  const c = container();
  return new GetAdminDashboard(c.sets, getAccountRepository(), c.attempts);
}

export function deleteExamSets(): DeleteExamSets {
  return new DeleteExamSets(container().sets);
}

export function countSetAttempts(): CountSetAttempts {
  return new CountSetAttempts(container().attempts);
}

export function getReviewLog(): GetReviewLog {
  return new GetReviewLog(container().sets, getAccountRepository());
}

export function getStudentDashboard(): GetStudentDashboard {
  const c = container();
  return new GetStudentDashboard(c.sets, c.attempts, c.holdings, c.grants);
}

export function getNewExams(): GetNewExams {
  const c = container();
  return new GetNewExams(c.sets, c.attempts, c.holdings);
}

export function markNewExamsSeen(): MarkNewExamsSeen {
  return new MarkNewExamsSeen(container().holdings);
}
