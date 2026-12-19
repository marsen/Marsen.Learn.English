import type { Account } from "@/domain/account/account";
import type { AccountRepository } from "@/domain/account/accountRepository";
import type { Role } from "@/domain/account/role";
import type { HoldingRepository } from "@/domain/collection/holdingRepository";
import { audioKeyFor, isAiVerdict, toPublicTiming } from "@/domain/examSet/bundle";
import type { ExamSetRepository } from "@/domain/examSet/examSetRepository";
import type { AttemptRepository } from "@/domain/exam/attemptRepository";
import type { AudioStorage } from "@/application/examSet/ports";
import { parseSetJson, transcriptOf } from "@/application/examSet/parseSetJson";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { buildReviewView } from "@/application/examSet/reviewView";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import type { Sha256 } from "@/application/shared/ports";
import { SEED_STUDENT_EMAIL, SEED_TEACHER_EMAIL, type SeedPick } from "./seedPlan";
import type { SeedFiles } from "./seedSource";

/**
 * dev 種子資料（#384）寫進資料庫：重用網站的 use case（上傳、審稿、設開放對象）和 repository，
 * 不另寫一份 SQL 版的規則。呼叫前資料庫要是剛清空、跑完 migration 的。
 */

/** 公開考卷（路人主線 e2e 用，#378；e2e/guest.spec.ts 也用這個編號） */
export const SEED_PUBLIC_SET_ID = "s1-sample-0001";

export type SeedDeps = {
  accounts: AccountRepository;
  sets: ExamSetRepository;
  attempts: AttemptRepository;
  holdings: HoldingRepository;
  storage: AudioStorage;
  sha256: Sha256;
  now?: () => Date;
};

export type SeedInput = {
  ownerEmail: string;
  picks: readonly SeedPick[];
  studentHolds: readonly string[];
  /** 挑中的考卷讀檔（照 pick.dir） */
  readPick: (pick: SeedPick) => Promise<SeedFiles>;
  /** 公開範例考卷（tests/fixtures/set.sample.json＋首頁範例錄音） */
  sample: SeedFiles;
};

export type SeedSummary = {
  accounts: { email: string; roles: Role[] }[];
  sets: { setId: string; title: string; status: string; access: string }[];
  studentHolds: string[];
};

async function addAccount(
  repo: AccountRepository,
  email: string,
  roles: Role[],
): Promise<Account> {
  const a = await repo.create(email);
  for (const role of roles) await repo.addRole(a.id, role);
  return { ...a, roles };
}

const fail = (what: string, detail: unknown): never => {
  throw new Error(`[seed] ${what}：${JSON.stringify(detail)}`);
};

export async function seedDatabase(
  deps: SeedDeps,
  input: SeedInput,
): Promise<SeedSummary> {
  const now = deps.now ?? (() => new Date());
  const owner = await addAccount(deps.accounts, input.ownerEmail, ["admin", "teacher"]);
  const teacher = await addAccount(deps.accounts, SEED_TEACHER_EMAIL, ["teacher"]);
  const student = await addAccount(deps.accounts, SEED_STUDENT_EMAIL, ["student"]);
  const summary: SeedSummary = {
    accounts: [owner, teacher, student].map((a) => ({ email: a.email, roles: a.roles })),
    sets: [],
    studentHolds: [...input.studentHolds],
  };

  // 公開範例考卷：錄音是首頁範例的，跟 set.json 宣告的雜湊不同，上傳檢查不會過；照 #378 直接寫入（公開＋合格）
  const parsed = parseSetJson(JSON.parse(input.sample.setJsonText));
  if (!parsed.ok) return fail("範例考卷格式不對", parsed.problems);
  const b = parsed.bundle;
  const sampleKey = audioKeyFor(b.set_id, deps.sha256.hex(input.sample.audio));
  await deps.storage.put(sampleKey, input.sample.audio, "audio/mpeg");
  const verdict = b.provenance.ai_review?.verdict;
  await deps.sets.save(
    {
      setId: b.set_id,
      title: b.title,
      topic: b.topic,
      questionCount: b.question_count,
      paper: b.paper,
      timing: toPublicTiming(b.timing),
      audioKey: sampleKey,
      aiVerdict: isAiVerdict(verdict) ? verdict : "pass",
      schemaMinor: b.schema_minor ?? 0,
      status: "approved",
      access: "public",
      uploadedBy: owner.id,
      uploadedAt: now(),
      deletedAt: null,
      unlistedAt: null,
    },
    {
      setId: b.set_id,
      answers: b.answers,
      provenance: b.provenance,
      transcript: transcriptOf(b),
    },
  );
  summary.sets.push({
    setId: b.set_id,
    title: b.title,
    status: "approved",
    access: "public",
  });

  // 完整考卷：照網站的流程上傳 → 審稿（全部 OK＝合格）→ 上架
  const upload = new UploadExamSet(
    deps.sets,
    deps.attempts,
    deps.storage,
    deps.sha256,
    1,
    now,
  );
  const review = new ReviewExamSet(deps.sets, now);
  const access = new SetExamAccess(deps.sets, now);
  for (const pick of input.picks) {
    const up = await upload.execute({ actor: owner, ...(await input.readPick(pick)) });
    if (!up.ok) fail(`上傳 ${pick.setId} 失敗`, up.problems);
    if (pick.status === "approved") {
      const [set, secret] = await Promise.all([
        deps.sets.findById(pick.setId),
        deps.sets.findPrivate(pick.setId),
      ]);
      if (!set || !secret) return fail(`找不到剛上傳的 ${pick.setId}`, null);
      const view = buildReviewView(set, secret, null);
      const verdicts = [null, ...view.questions.map((q) => q.questionId)].map(
        (target) => ({
          target,
          ok: true,
        }),
      );
      const r = await review.execute({ actor: owner, setId: pick.setId, verdicts });
      if (!r.ok) fail(`審稿 ${pick.setId} 失敗`, r.problems);
    }
    const a = await access.execute({
      actor: owner,
      setId: pick.setId,
      access: pick.access,
    });
    if (!a.ok) fail(`上架 ${pick.setId} 失敗`, a.problem);
    summary.sets.push({
      setId: pick.setId,
      title: pick.title,
      status: pick.status,
      access: pick.access,
    });
  }

  // 測試學生已經擁有的：照註冊送的規則（grantRule.ts）寫，之後第一次看考卷再補到註冊送的份數
  for (const [i, setId] of input.studentHolds.entries()) {
    await deps.holdings.grant({
      accountId: student.id,
      setId,
      scope: "full",
      source: "signup",
      sourceRef: `signup#${i + 1}`,
      acquiredAt: now(),
      maxUses: null,
    });
  }
  return summary;
}
