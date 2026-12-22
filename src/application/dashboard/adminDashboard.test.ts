import { verdictsFor } from "../../../tests/reviewVerdicts";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { readFileSync } from "node:fs";
import { GetAdminDashboard } from "./adminDashboard";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { DeleteExamSets } from "@/application/examSet/deleteExamSets";
import { CountSetAttempts } from "@/application/examSet/countSetAttempts";
import { GetTrialExam } from "@/application/exam/getTrialExam";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { InMemoryAccountRepository } from "@/infrastructure/persistence/inMemoryAccountRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";

/** 下架後多久才能覆蓋（#364；正式環境由 SET_UNLIST_WAIT_SECONDS 設定） */
const UNLIST_WAIT_MS = 60 * 60 * 1000;

const sha256 = new NodeSha256();
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
    "utf8",
  ),
);

let sets: InMemoryExamSetRepository;
let accounts: InMemoryAccountRepository;
let attempts: InMemoryAttemptRepository;
let storage: InMemoryAudioStorage;
let admin: Account;
let teacher: Account;

const make = async (email: string, roles: Role[]): Promise<Account> => {
  const a = await accounts.create(email);
  await accounts.setRoles(a.id, roles);
  return { ...a, roles };
};

async function addSet(setId: string) {
  const audio = new Uint8Array(20_000).map((_, i) => (i + setId.length) % 251);
  const b = structuredClone(fixture);
  b.set_id = setId;
  b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
  await new UploadExamSet(sets, attempts, storage, sha256, UNLIST_WAIT_MS).execute({
    actor: admin,
    setJsonText: JSON.stringify(b),
    audio,
  });
}

const review = (setId: string, decision: "approved" | "rejected", comment?: string) =>
  new ReviewExamSet(sets).execute({
    actor: teacher,
    setId,
    verdicts: verdictsFor(decision),
    comment,
    notes: decision === "rejected" ? [{ target: "q07", text: "答案卡太窄" }] : [],
  });

/** 固定的「現在」（遠在帳號建立時間之後，所以測試帳號都不算近 7 天註冊） */
const NOW = new Date("2100-01-08T00:00:00Z");
const DAY = 24 * 60 * 60 * 1000;
const ago = (days: number) => new Date(NOW.getTime() - days * DAY);

const dashboard = (actor: Account) =>
  new GetAdminDashboard(sets, accounts, attempts).execute({ actor, now: NOW });

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  accounts = new InMemoryAccountRepository();
  attempts = new InMemoryAttemptRepository();
  storage = new InMemoryAudioStorage();
  admin = await make("admin@marsen.me", ["admin"]);
  teacher = await make("wang@marsen.me", ["teacher"]);
  for (const id of ["s1-a", "s1-b", "s1-c", "s1-d"]) await addSet(id);
  await review("s1-a", "approved");
  await review("s1-b", "approved");
  await new SetExamAccess(sets).execute({
    actor: admin,
    setId: "s1-b",
    access: "members",
  });
  await review("s1-c", "rejected", "情境跟錄音對不上");
});

describe("GetAdminDashboard", () => {
  it("應該算出各種狀態的數量", async () => {
    expect((await dashboard(admin))?.counts).toEqual({
      pending: 1,
      readyToList: 1,
      rejected: 1,
      listed: 1,
      public: 0,
    });
  });

  it("應該列出老師通過、還沒上架的題組與審稿老師", async () => {
    const view = await dashboard(admin);
    expect(view?.readyToList.map((r) => r.set.setId)).toEqual(["s1-a"]);
    expect(view?.readyToList[0].reviewerEmail).toBe("wang@marsen.me");
  });

  it("應該列出老師退回的題組與回饋", async () => {
    const [r] = (await dashboard(admin))?.rejected ?? [];
    expect(r.set.setId).toBe("s1-c");
    expect(r.comment).toBe("情境跟錄音對不上");
    expect(r.notes).toEqual([{ target: "q07", text: "答案卡太窄" }]);
    expect(r.feedback).toContain("Decision: REJECTED");
    expect(r.feedback).toContain("- [Teacher] 答案卡太窄");
  });

  it("應該在整理不出審稿頁時給簡短版，整段意見寫成 section", async () => {
    await sets.saveReview({
      ...(await sets.findReview("s1-c"))!,
      notes: [
        { target: "s1", text: "用詞怪" },
        { target: "q07", text: "太窄" },
        { target: null, text: "太快" },
      ],
    });
    vi.spyOn(sets, "findPrivate").mockResolvedValue(null);
    const [r] = (await dashboard(admin))?.rejected ?? [];
    expect(r.feedback).toContain(
      "- [section 1] 用詞怪\n- [q07] 太窄\n- [whole set] 太快",
    );
  });

  it("應該在三個區塊複製的回饋（完整版、簡短版）都不含審稿老師的 email，畫面上的 email 照舊", async () => {
    const reviewed = async () => {
      const v = (await dashboard(admin))!;
      return [...v.readyToList, ...v.rejected, ...v.listedReviewed];
    };
    const full = await reviewed();
    vi.spyOn(sets, "findPrivate").mockResolvedValue(null);
    const short = await reviewed();
    for (const rows of [full, short]) {
      expect(rows.map((r) => r.set.setId)).toEqual(["s1-a", "s1-c", "s1-b"]);
      for (const r of rows) {
        expect(r.reviewerEmail).toBe("wang@marsen.me");
        expect(r.feedback).toContain(`# Teacher review: ${r.set.setId}`);
        expect(r.feedback).not.toContain("@");
      }
    }
    for (const r of full) expect(r.feedback).toMatch(/^Reviewed: \d{4}-\d\d-\d\d$/m);
  });

  it("應該讓通過的題組也能複製回饋", async () => {
    const [r] = (await dashboard(admin))?.readyToList ?? [];
    expect(r.feedback).toContain("Decision: APPROVED");
  });

  it("應該列出已上架（會員、公開）且老師通過的題組，附回饋，最近審的在前", async () => {
    await addSet("s1-e");
    await review("s1-e", "approved", "公開的這套很好");
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: "s1-e",
      access: "public",
    });
    for (const [setId, at] of [
      ["s1-b", "2026-12-01T00:00:00Z"],
      ["s1-e", "2026-12-02T00:00:00Z"],
    ])
      await sets.saveReview({
        ...(await sets.findReview(setId))!,
        reviewedAt: new Date(at),
      });
    const view = (await dashboard(admin))!;
    expect(view.listedReviewed.map((r) => r.set.setId)).toEqual(["s1-e", "s1-b"]);
    const [r] = view.listedReviewed;
    expect(r.reviewerEmail).toBe("wang@marsen.me");
    expect(r.feedback).toContain("# Teacher review: s1-e");
    expect(r.feedback).toContain("Decision: APPROVED");
    expect(r.feedback).toContain("Overall comment: 公開的這套很好");
  });

  it("應該不把待審的列進已上架的回饋，同一套也不會出現在兩個區塊", async () => {
    const view = (await dashboard(admin))!;
    const ids = [...view.readyToList, ...view.rejected, ...view.listedReviewed].map(
      (r) => r.set.setId,
    );
    expect(ids).not.toContain("s1-d");
    expect([...ids].sort()).toEqual(["s1-a", "s1-b", "s1-c"]);
  });

  it("應該不給沒有上架權限的人看（老師）", async () => {
    expect(await dashboard(teacher)).toBeNull();
  });
});

describe("DeleteExamSets", () => {
  const del = (actor: Account, ...setIds: string[]) =>
    new DeleteExamSets(sets).execute({ actor, setIds });

  it("應該刪掉任何狀態的題組（刪除標記），錄音檔留著（#345）", async () => {
    const keys = await Promise.all(
      ["s1-a", "s1-c", "s1-d"].map(async (id) => (await sets.findById(id))!.audioKey),
    );
    expect(await del(admin, "s1-a", "s1-c", "s1-d")).toEqual({ ok: true, deleted: 3 });
    for (const id of ["s1-a", "s1-c", "s1-d"]) {
      expect(await sets.findById(id)).toBeNull();
      expect((await sets.findForAttempt(id))?.deletedAt).toBeInstanceOf(Date);
    }
    for (const key of keys) expect(await storage.get(key)).not.toBeNull();
    expect(await sets.findById("s1-b")).not.toBeNull();
  });

  it("應該刪掉有人寫過的題組，作答紀錄留著", async () => {
    const attempt = await attempts.create({
      setId: "s1-a",
      accountId: null,
      guestId: "g",
      startedAt: new Date(),
    });
    expect((await del(admin, "s1-a")).ok).toBe(true);
    expect(await sets.findById("s1-a")).toBeNull();
    expect(await attempts.findById(attempt.id)).not.toBeNull();
  });

  it("應該略過不存在的題組", async () => {
    expect(await del(admin, "nope", "s1-c")).toEqual({ ok: true, deleted: 1 });
  });

  it("應該在刪掉公開題組後，沒有免費試卷", async () => {
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: "s1-a",
      access: "public",
    });
    await del(admin, "s1-a");
    expect(await new GetTrialExam(sets).execute()).toBeNull();
  });

  it("應該只讓管理員刪", async () => {
    expect((await del(teacher, "s1-c")).ok).toBe(false);
    expect(await sets.findById("s1-c")).not.toBeNull();
  });
});

describe("CountSetAttempts", () => {
  it("應該給管理員每套被寫過幾次，沒人寫過是 0", async () => {
    await attempts.create({
      setId: "s1-a",
      accountId: null,
      guestId: "g",
      startedAt: new Date(),
    });
    await attempts.create({
      setId: "s1-a",
      accountId: null,
      guestId: "h",
      startedAt: new Date(),
    });
    expect(
      await new CountSetAttempts(attempts).execute({
        actor: admin,
        setIds: ["s1-a", "s1-b"],
      }),
    ).toEqual({ "s1-a": 2, "s1-b": 0 });
  });

  it("應該不給老師", async () => {
    expect(
      await new CountSetAttempts(attempts).execute({ actor: teacher, setIds: ["s1-a"] }),
    ).toBeNull();
  });
});

describe("GetAdminDashboard 近 7 天人數", () => {
  it("應該算開始考、交卷、第二次考的人，路人算、管理員和老師不算", async () => {
    const student = await make("amy@example.com", ["student"]);
    // 學生：期間前考過一次、期間內再考並交卷 → 開始考、交卷、第二次考
    await attempts.create({
      setId: "s1-a",
      accountId: student.id,
      guestId: null,
      startedAt: ago(10),
    });
    const again = await attempts.create({
      setId: "s1-a",
      accountId: student.id,
      guestId: null,
      startedAt: ago(1),
    });
    await attempts.submit(again.id, {}, { score: 0, total: 0, results: [] }, ago(1));
    // 路人：期間內第一次考 → 只算開始考
    await attempts.create({
      setId: "s1-a",
      accountId: null,
      guestId: "g",
      startedAt: ago(2),
    });
    // 管理員自己測試 → 不算
    await attempts.create({
      setId: "s1-a",
      accountId: admin.id,
      guestId: null,
      startedAt: ago(3),
    });
    await attempts.create({
      setId: "s1-a",
      accountId: admin.id,
      guestId: null,
      startedAt: ago(2),
    });

    const view = await dashboard(admin);
    expect(view?.activity).toEqual({
      started: 2,
      submitted: 1,
      registered: 0,
      returning: 1,
    });
  });
});
