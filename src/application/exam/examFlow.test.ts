import { verdictsFor } from "../../../tests/reviewVerdicts";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { readFileSync } from "node:fs";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { GetExamSetAudio } from "@/application/examSet/getExamSetAudio";
import { DeleteExamSets } from "@/application/examSet/deleteExamSets";
import { ListAvailableExams } from "./listAvailableExams";
import { StartExam } from "./startExam";
import { OpenExam } from "./openExam";
import { SubmitExam } from "./submitExam";
import { GetAttemptResult } from "./getAttemptResult";
import { ClaimGuestAttempts } from "./claimGuestAttempts";
import { ListMyAttempts } from "./listMyAttempts";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { HOLDING_SOURCES, type HoldingSource } from "@/domain/collection/holding";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { InMemoryRateLimiter } from "@/infrastructure/limits/inMemoryRateLimiter";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GrantHoldings } from "@/application/collection/grantHoldings";

/** 下架後多久才能覆蓋（#364；正式環境由 SET_UNLIST_WAIT_SECONDS 設定） */
const UNLIST_WAIT_MS = 60 * 60 * 1000;

const sha256 = new NodeSha256();
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
    "utf8",
  ),
);

const account = (id: string, roles: Role[]): Account => ({
  id,
  email: `${id}@marsen.me`,
  roles,
  createdAt: new Date(),
});
const admin = account("admin", ["admin"]);
const teacher = account("teacher", ["teacher"]);
const student = account("student", ["student"]);
const student2 = account("student2", ["student"]);
const guest = null;

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let storage: InMemoryAudioStorage;
let holdings: InMemoryHoldingRepository;

/** 讓帳號擁有這張（預設像 migration 補發的 legacy） */
const own = (accountId: string, setId: string, source: HoldingSource = "legacy") =>
  holdings.grant({
    accountId,
    setId,
    scope: "full",
    source,
    sourceRef: null,
    acquiredAt: new Date(),
    maxUses: null,
  });

/** 上傳一套題；decision 有給就審稿 */
async function addSet(setId: string, decision?: "approved" | "rejected") {
  const audio = new Uint8Array(20_000).map((_, i) => (i + setId.length) % 251);
  const b = structuredClone(fixture);
  b.set_id = setId;
  b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
  await new UploadExamSet(sets, attempts, storage, sha256, UNLIST_WAIT_MS).execute({
    actor: admin,
    setJsonText: JSON.stringify(b),
    audio,
  });
  await new SetExamAccess(sets).execute({ actor: admin, setId, access: "members" });
  if (decision)
    await new ReviewExamSet(sets).execute({
      actor: teacher,
      setId,
      verdicts: verdictsFor(decision),
    });
}

/** 路人的瀏覽器識別：預設是同一個瀏覽器 */
const BROWSER = "browser-1";
const gid = (actor: Account | null, guestId = BROWSER) => (actor ? null : guestId);

const list = (actor: Account | null) =>
  new ListAvailableExams(
    sets,
    attempts,
    holdings,
    new GrantHoldings(
      holdings,
      { signupCount: 3, inviteMax: 5 },
      new InMemoryInviteRepository(),
    ),
  )
    .execute({ actor })
    .then((xs) => xs.map((x) => x.setId).sort());
/** 考卷清單上每張寫的出處（#385） */
const sources = async (actor: Account | null) =>
  Object.fromEntries(
    (
      await new ListAvailableExams(
        sets,
        attempts,
        holdings,
        new GrantHoldings(
          holdings,
          { signupCount: 0, inviteMax: 5 },
          new InMemoryInviteRepository(),
        ),
      ).execute({ actor })
    ).map((x) => [x.setId, x.source]),
  );
const start = (actor: Account | null, setId: string, guestId?: string) =>
  new StartExam(sets, attempts, holdings).execute({
    actor,
    guestId: gid(actor, guestId),
    setId,
  });
const submit = (
  actor: Account | null,
  attemptId: string,
  answers: Record<string, unknown>,
  guestId?: string,
) =>
  new SubmitExam(sets, attempts).execute({
    actor,
    guestId: gid(actor, guestId),
    attemptId,
    answers,
  });

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  storage = new InMemoryAudioStorage();
  holdings = new InMemoryHoldingRepository(sets);
  await addSet("s1-public", "approved");
  await addSet("s1-members", "approved");
  await addSet("s1-pending");
  await addSet("s1-rejected", "rejected");
  await new SetExamAccess(sets).execute({
    actor: admin,
    setId: "s1-public",
    access: "public",
  });
  // 兩位學生都擁有上架的合格考卷（#370 起要擁有才能考）
  await own("student", "s1-members");
  await own("student2", "s1-members");
});

describe("SetExamAccess", () => {
  it("應該只讓管理員設定開放對象", async () => {
    const r = await new SetExamAccess(sets).execute({
      actor: teacher,
      setId: "s1-members",
      access: "public",
    });
    expect(r.ok).toBe(false);
    expect((await sets.findById("s1-members"))?.access).toBe("members");
  });

  it("應該擋下不合法的開放對象", async () => {
    const r = await new SetExamAccess(sets).execute({
      actor: admin,
      setId: "s1-members",
      access: "vip",
    });
    expect(r.ok).toBe(false);
  });
});

describe("ListAvailableExams", () => {
  it("應該讓路人只看到公開的考卷", async () => {
    expect(await list(guest)).toEqual(["s1-public"]);
  });

  it("應該讓學生看到擁有的＋公開的，老師看到所有上架的（合格＋待審，#377）", async () => {
    expect(await list(student)).toEqual(["s1-members", "s1-public"]);
    expect(await list(teacher)).toEqual(["s1-members", "s1-pending", "s1-public"]);
  });

  it("應該讓管理員兼老師看到所有上架的（#377）", async () => {
    const both = account("admin-teacher", ["admin", "teacher"]);
    expect(await list(both)).toEqual(["s1-members", "s1-pending", "s1-public"]);
  });

  it("應該不讓老師看到下架、退回、刪除的考卷（#377）", async () => {
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: "s1-pending",
      access: "unlisted",
    });
    await new DeleteExamSets(sets).execute({ actor: admin, setIds: ["s1-members"] });
    expect(await list(teacher)).toEqual(["s1-public"]);
  });

  it("應該讓只有管理員角色的帳號一張都看不到", async () => {
    expect(await list(admin)).toEqual([]);
  });
  it("應該讓待審的題組設成公開後，路人也能寫，原本公開的改成上架", async () => {
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: "s1-pending",
      access: "public",
    });
    expect(await list(guest)).toEqual(["s1-pending"]);
    expect((await sets.findById("s1-public"))?.access).toBe("members");
    expect((await start(guest, "s1-pending")).ok).toBe(true);
  });
});

describe("ListAvailableExams 的出處（#385）", () => {
  it.each(HOLDING_SOURCES)("應該讓學生看到擁有的考卷是 %s 來的", async (source) => {
    const s = account(`from-${source}`, ["student"]);
    await own(s.id, "s1-members", source);
    expect(await sources(s)).toEqual({ "s1-members": source, "s1-public": null });
  });

  it("應該在公開考卷剛好有擁有時也附出處", async () => {
    await own("student", "s1-public", "trial");
    expect((await sources(student))["s1-public"]).toBe("trial");
  });

  it("應該不附給純老師（就算有回填的 legacy）和路人；老師兼學生照學生附", async () => {
    await own("teacher", "s1-members");
    expect(await sources(teacher)).toEqual({
      "s1-members": null,
      "s1-pending": null,
      "s1-public": null,
    });
    expect(await sources(guest)).toEqual({ "s1-public": null });
    const both = account("teacher", ["teacher", "student"]);
    expect((await sources(both))["s1-members"]).toBe("legacy");
  });

  it("應該在開考後出處還在", async () => {
    expect((await start(student, "s1-members")).ok).toBe(true);
    expect((await sources(student))["s1-members"]).toBe("legacy");
  });

  it("應該在來源不認得時不附出處，考卷照常列出、照常能考", async () => {
    const s = account("future", ["student"]);
    await own(s.id, "s1-members", "from-the-future" as HoldingSource);
    expect(await sources(s)).toEqual({ "s1-members": null, "s1-public": null });
    expect((await start(s, "s1-members")).ok).toBe(true);
  });
});

describe("StartExam", () => {
  it("應該給考生題目卷與時間軸，不含答案", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    expect(r.sheet.paper.title).toBe(fixture.paper.title);
    expect(JSON.stringify(r.sheet)).not.toContain(fixture.answers.answers[0].note);
    expect((await attempts.findById(r.sheet.attemptId))?.accountId).toBe("student");
  });

  it("應該擋下路人考會員考卷、任何人考未合格的會員考卷", async () => {
    expect((await start(guest, "s1-members")).ok).toBe(false);
    expect((await start(guest, "s1-pending")).ok).toBe(false);
    expect((await start(student, "s1-rejected")).ok).toBe(false);
    expect((await start(admin, "s1-public")).ok).toBe(false);
    expect((await start(student, "nope")).ok).toBe(false);
  });

  it("應該讓路人考公開考卷，作答沒有帳號", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    expect((await attempts.findById(r.sheet.attemptId))?.accountId).toBeNull();
  });
});

describe("OpenExam（考卷頁）", () => {
  const open = (actor: Account | null, setId: string) =>
    new OpenExam(sets, attempts, holdings).execute({ actor, guestId: gid(actor), setId });

  it("應該讓路人打開唯一的公開考卷", async () => {
    const r = await open(guest, "s1-public");
    expect(r.ok && r.exam.setId).toBe("s1-public");
  });

  it("應該要路人先登入：非公開考卷和不存在的編號結果一樣", async () => {
    expect(await open(guest, "s1-members")).toEqual({ ok: false, reason: "login" });
    expect(await open(guest, "s1-pending")).toEqual({ ok: false, reason: "login" });
    expect(await open(guest, "nope")).toEqual({ ok: false, reason: "login" });
  });

  it("應該在路人時不用網址上的編號查題組", async () => {
    const findById = vi.spyOn(sets, "findById");
    await open(guest, "s1-members");
    expect(findById).not.toHaveBeenCalled();
  });

  it("應該讓學生、老師打開能考的考卷", async () => {
    expect((await open(student, "s1-members")).ok).toBe(true);
    expect((await open(teacher, "s1-public")).ok).toBe(true);
  });

  it("應該讓老師打開待審的上架考卷，退回的回 notFound（#377）", async () => {
    expect((await open(teacher, "s1-pending")).ok).toBe(true);
    expect(await open(teacher, "s1-rejected")).toEqual({ ok: false, reason: "notFound" });
  });

  it("應該讓老師、管理員打開不存在的考卷時回 missing，學生照舊回 notFound", async () => {
    expect(await open(teacher, "nope")).toEqual({ ok: false, reason: "missing" });
    expect(await open(admin, "nope")).toEqual({ ok: false, reason: "missing" });
    expect(await open(student, "nope")).toEqual({ ok: false, reason: "notFound" });
  });

  it("應該對學生登入後不能考的考卷一律回 notFound，不分不存在或沒權限", async () => {
    const notFound = { ok: false, reason: "notFound" };
    expect(await open(student, "nope")).toEqual(notFound);
    expect(await open(student, "s1-pending")).toEqual(notFound);
    expect(await open(student, "s1-rejected")).toEqual(notFound);
    expect(await open(admin, "s1-public")).toEqual(notFound);
    expect(await open(admin, "s1-members")).toEqual(notFound);
  });

  describe("下架的考卷（#278）", () => {
    beforeEach(async () => {
      await new SetExamAccess(sets).execute({
        actor: admin,
        setId: "s1-members",
        access: "unlisted",
      });
    });

    it("應該對老師、管理員明講下架了（他們在題組清單本來就看得到）", async () => {
      const unlisted = { ok: false, reason: "unlisted" };
      expect(await open(teacher, "s1-members")).toEqual(unlisted);
      expect(await open(admin, "s1-members")).toEqual(unlisted);
    });

    it("應該對學生只說不能考，就算擁有也不說是下架（不分不存在、沒擁有）", async () => {
      expect(await open(student, "s1-members")).toEqual({
        ok: false,
        reason: "notFound",
      });
    });

    it("應該照樣要路人先登入，不透露考卷存不存在", async () => {
      expect(await open(guest, "s1-members")).toEqual({ ok: false, reason: "login" });
    });

    it("應該在學生下架前開始考的那一場照樣能續交", async () => {
      await new SetExamAccess(sets).execute({
        actor: admin,
        setId: "s1-members",
        access: "members",
      });
      await start(student, "s1-members");
      await new SetExamAccess(sets).execute({
        actor: admin,
        setId: "s1-members",
        access: "unlisted",
      });
      expect(await open(student, "s1-members")).toMatchObject({
        ok: true,
        canStart: false,
      });
    });
  });
});

describe("SubmitExam", () => {
  it("應該存下這張考卷的答案，只能交一次", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    const id = r.sheet.attemptId;
    expect(await submit(student, id, { q01: " 37 ", q99: "hack" })).toEqual({
      ok: true,
      attemptId: id,
      overdue: false,
    });
    const saved = await attempts.findById(id);
    expect(saved?.answers?.q01).toBe("37");
    expect(saved?.answers && "q99" in saved.answers).toBe(false);
    expect(Object.keys(saved?.answers ?? {})).toHaveLength(10);
    expect(await submit(student, id, { q01: "47" })).toEqual({
      ok: false,
      reason: "already_submitted",
    });
  });

  it("應該不讓別人交別人的卷", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    expect(await submit(student2, r.sheet.attemptId, {})).toEqual({
      ok: false,
      reason: "not_found",
    });
    expect(await submit(guest, r.sheet.attemptId, {})).toEqual({
      ok: false,
      reason: "not_found",
    });
  });

  it("應該讓路人交自己的試寫卷", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    expect((await submit(guest, r.sheet.attemptId, { q01: "37" })).ok).toBe(true);
  });
});

describe("GetExamSetAudio（審稿路由）", () => {
  it("應該只給審稿的人，考生（就算考卷能考）拿不到（#345 D5）", async () => {
    const get = new GetExamSetAudio(sets, storage, new InMemoryRateLimiter());
    for (const actor of [guest, student])
      expect(
        await get.execute({ actor, setId: "s1-public", requester: null }),
      ).toBeNull();
    expect(
      await get.execute({ actor: teacher, setId: "s1-pending", requester: null }),
    ).not.toBeNull();
  });

  it("應該不給已刪除的題組", async () => {
    await new DeleteExamSets(sets).execute({ actor: admin, setIds: ["s1-pending"] });
    // 同一個 storage：刪除不刪錄音檔（D4），拿不到只能是因為題組已刪除
    const get = new GetExamSetAudio(sets, storage, new InMemoryRateLimiter());
    expect(
      await get.execute({ actor: teacher, setId: "s1-pending", requester: null }),
    ).toBeNull();
  });
});

describe("批改與結果", () => {
  const result = (actor: Account | null, attemptId: string, guestId?: string) =>
    new GetAttemptResult(sets, attempts).execute({
      actor,
      guestId: gid(actor, guestId),
      attemptId,
    });

  it("應該在題組刪掉後，成績頁照樣看得到原標題、分數、題目與依據（#345 D3）", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    const id = r.sheet.attemptId;
    await submit(student, id, { q01: "37" });
    await new DeleteExamSets(sets).execute({
      actor: admin,
      setIds: ["s1-members"],
    });
    const v = await result(student, id);
    expect(v?.title).toBe(fixture.title);
    expect(v?.score).toBe(1);
    expect(v?.results).toHaveLength(10);
    // 刪除只是標記：題目卷、答案卡都還在
    expect(v?.results.every((x) => x.prompt !== null)).toBe(true);
    expect(v?.answerKeyVisible).toBe(true);
  });

  it("應該在交卷時批改，結果頁看得到分數、每題對錯與正解", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    const id = r.sheet.attemptId;
    // q01 標準答案 37（只寫數字）、q02 Maple Court、q07 morning（也接受 mornings）
    await submit(student, id, {
      q01: "37",
      q02: "maple court",
      q07: "mornings",
      q03: "Brantwod",
    });
    const v = await result(student, id);
    expect(v?.total).toBe(10);
    expect(v?.score).toBe(3);
    const byQ = Object.fromEntries((v?.results ?? []).map((x) => [x.questionId, x]));
    expect(byQ.q01).toMatchObject({ number: 1, correct: true, expected: "37" });
    expect(byQ.q03).toMatchObject({
      correct: false,
      given: "Brantwod",
      expected: "Brantwood",
    });
    expect(byQ.q04.correct).toBe(false);
    // 這套是 2.0，沒有逐字稿：學生也沒有依據
    expect(byQ.q01.evidence).toBeNull();
    // 每題帶題目卷上那一列，給結果卡用
    expect(byQ.q01.prompt).toMatchObject({ kind: "form", heading: "Personal details" });
    expect(byQ.q01.section).toBeNull();
  });

  it("應該只讓本人看自己的結果；還沒交卷看不到", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    expect(await result(student, r.sheet.attemptId)).toBeNull();
    await submit(student, r.sheet.attemptId, {});
    expect(await result(student, r.sheet.attemptId)).not.toBeNull();
    expect(await result(student2, r.sheet.attemptId)).toBeNull();
    expect(await result(guest, r.sheet.attemptId)).toBeNull();
  });

  it("應該讓路人看自己試寫的分數與對錯，但看不到正解", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    await submit(guest, r.sheet.attemptId, { q01: "37" });
    const v = await result(guest, r.sheet.attemptId);
    expect(v?.score).toBe(1);
    expect(v?.answerKeyVisible).toBe(false);
    expect(v?.results.every((x) => x.expected === null && x.accepted.length === 0)).toBe(
      true,
    );
    expect(v?.results[0].correct).toBe(true);
    // 題目是考生本來就看得到的內容，路人也有
    expect(v?.results[0].prompt).not.toBeNull();
  });

  it("應該不讓別的瀏覽器看或交路人的作答（拿到網址也一樣）", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    expect((await submit(guest, r.sheet.attemptId, {}, "browser-2")).ok).toBe(false);
    await submit(guest, r.sheet.attemptId, {});
    expect(await result(guest, r.sheet.attemptId, "browser-2")).toBeNull();
  });

  it("應該讓路人註冊後，把試寫的作答移到帳號名下並看到正解", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    await submit(guest, r.sheet.attemptId, { q01: "37" });
    const other = await start(guest, "s1-public", "browser-2");
    if (!other.ok) throw new Error(other.reason);

    const claimed = await new ClaimGuestAttempts(
      attempts,
      new InMemoryHoldingRepository(),
    ).execute({
      accountId: "student",
      guestIds: [BROWSER],
    });
    expect(claimed).toEqual([r.sheet.attemptId]);
    const v = await result(student, r.sheet.attemptId);
    expect(v?.answerKeyVisible).toBe(true);
    expect(v?.results[0].expected).toBe("37");
    // 移走之後，路人身分就看不到了；別的瀏覽器的作答不受影響
    expect(await result(guest, r.sheet.attemptId)).toBeNull();
    expect((await attempts.findById(other.sheet.attemptId))?.accountId).toBeNull();
  });

  it("應該擋下沒有瀏覽器識別的路人", async () => {
    const r = await new StartExam(
      sets,
      attempts,
      new InMemoryHoldingRepository(),
    ).execute({
      actor: null,
      guestId: null,
      setId: "s1-public",
    });
    expect(r.ok).toBe(false);
  });
});

describe("ListMyAttempts", () => {
  const history = (actor: Account) =>
    new ListMyAttempts(sets, attempts).execute({ actor });

  it("應該列出自己交過卷的紀錄，新的在前，沒交卷的不列", async () => {
    const first = await start(student, "s1-members");
    const second = await start(student, "s1-public");
    const unfinished = await start(student, "s1-public");
    if (!first.ok || !second.ok || !unfinished.ok) throw new Error("start");
    await submit(student, first.sheet.attemptId, { q01: "37" });
    await new Promise((r) => setTimeout(r, 5));
    await submit(student, second.sheet.attemptId, {});
    const list = await history(student);
    expect(list?.map((x) => [x.attemptId, x.score])).toEqual([
      [second.sheet.attemptId, 0],
      [first.sheet.attemptId, 1],
    ]);
    expect(list?.[0].title).toBe(fixture.title);
  });

  it("應該只列自己的，別人的看不到", async () => {
    const r = await start(student, "s1-members");
    if (!r.ok) throw new Error(r.reason);
    await submit(student, r.sheet.attemptId, {});
    expect(await history(student2)).toEqual([]);
  });

  it("應該不給沒有考試紀錄權限的帳號（只有管理員角色）", async () => {
    expect(await history(admin)).toBeNull();
  });

  it("應該包含註冊前以路人身分試寫、後來移過來的作答", async () => {
    const r = await start(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    await submit(guest, r.sheet.attemptId, { q01: "37" });
    await new ClaimGuestAttempts(attempts, new InMemoryHoldingRepository()).execute({
      accountId: "student",
      guestIds: [BROWSER],
    });
    expect((await history(student))?.map((x) => x.attemptId)).toEqual([
      r.sheet.attemptId,
    ]);
  });
});

describe("跨裝置認領", () => {
  it("應該在 A 瀏覽器寫考卷、B 裝置（沒有路人識別）輸入登入碼時，作答仍移到新帳號", async () => {
    const r = await start(guest, "s1-public", "browser-A");
    if (!r.ok) throw new Error(r.reason);
    await submit(guest, r.sheet.attemptId, { q01: "37" }, "browser-A");
    // 輸入登入碼的 B 裝置沒有 cookie（null）；登入碼裡記的是 A
    const claimed = await new ClaimGuestAttempts(
      attempts,
      new InMemoryHoldingRepository(),
    ).execute({
      accountId: "student",
      guestIds: ["browser-A", null],
    });
    expect(claimed).toEqual([r.sheet.attemptId]);
    const v = await new GetAttemptResult(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: r.sheet.attemptId,
    });
    expect(v?.answerKeyVisible).toBe(true);
  });

  it("應該合併兩個瀏覽器的作答，新的在前", async () => {
    const a = await start(guest, "s1-public", "browser-A");
    await new Promise((res) => setTimeout(res, 5));
    const b = await start(guest, "s1-public", "browser-B");
    if (!a.ok || !b.ok) throw new Error("start");
    const claimed = await new ClaimGuestAttempts(
      attempts,
      new InMemoryHoldingRepository(),
    ).execute({
      accountId: "student",
      guestIds: ["browser-A", "browser-B", "browser-A"],
    });
    expect(claimed).toEqual([b.sheet.attemptId, a.sheet.attemptId]);
  });
});

describe("要擁有才能考（#370）", () => {
  const newStudent = account("newbie", ["student"]);
  const open = (actor: Account | null, setId: string) =>
    new OpenExam(sets, attempts, holdings).execute({ actor, guestId: gid(actor), setId });

  it("應該讓沒擁有的學生在清單、考卷頁、開考都跟考卷不存在一樣", async () => {
    // student2 只擁有 s1-members；s1-pending 在池裡但他沒擁有
    expect(await list(student2)).toEqual(["s1-members", "s1-public"]);
    expect(await open(student2, "s1-pending")).toEqual(await open(student2, "nope"));
    expect(await start(student2, "s1-pending")).toEqual(await start(student2, "nope"));
    expect(await start(student2, "s1-pending")).toEqual({
      ok: false,
      reason: "not_available",
    });
  });

  it("應該讓新學生看清單時拿到註冊送的，池裡待審的也拿得到、考得到", async () => {
    // 池子：s1-members、s1-pending（公開、退回的不在池裡），註冊送 3 份 → 兩份都拿到
    expect(await list(newStudent)).toEqual(["s1-members", "s1-pending", "s1-public"]);
    expect(
      holdings
        .all()
        .filter((h) => h.accountId === "newbie")
        .map((h) => h.source),
    ).toEqual(["signup", "signup"]);
    expect((await start(newStudent, "s1-pending")).ok).toBe(true);
    expect((await open(newStudent, "s1-pending")).ok).toBe(true);
  });

  it("應該在老師退回後不讓擁有的人開新的一場，進行中的照樣交得完", async () => {
    await own("student", "s1-pending");
    const r = await start(student, "s1-pending");
    if (!r.ok) throw new Error(r.reason);
    await new ReviewExamSet(sets).execute({
      actor: teacher,
      setId: "s1-pending",
      verdicts: verdictsFor("rejected"),
    });
    expect((await start(student, "s1-pending")).ok).toBe(false);
    expect(await list(student)).toEqual(["s1-members", "s1-public"]);
    expect(await open(student, "s1-pending")).toMatchObject({
      ok: true,
      canStart: false,
    });
    expect((await submit(student, r.sheet.attemptId, { q01: "37" })).ok).toBe(true);
    // 擁有不收回：老師改判合格就又能考
    await new ReviewExamSet(sets).execute({
      actor: teacher,
      setId: "s1-pending",
      verdicts: verdictsFor("approved"),
    });
    expect((await start(student, "s1-pending")).ok).toBe(true);
  });

  it("應該讓老師不用擁有就考所有上架的（合格＋待審，#377），但不能考退回的", async () => {
    expect((await start(teacher, "s1-members")).ok).toBe(true);
    expect((await start(teacher, "s1-pending")).ok).toBe(true);
    expect((await start(teacher, "s1-rejected")).ok).toBe(false);
    expect(holdings.all().filter((h) => h.accountId === "teacher")).toEqual([]);
  });

  it("應該讓學生沒擁有時還是不能考待審的（#377 不改學生）", async () => {
    expect((await start(student, "s1-pending")).ok).toBe(false);
  });

  it("應該開考不再寫擁有（擁有只從發放規則來）", async () => {
    const before = holdings.all().length;
    expect((await start(student, "s1-members")).ok).toBe(true);
    expect((await start(guest, "s1-public")).ok).toBe(true);
    expect(holdings.all()).toHaveLength(before);
  });
});

describe("認領時記擁有（#368）", () => {
  let holdings: InMemoryHoldingRepository;
  const startWith = (actor: Account | null, setId: string, guestId?: string) =>
    new StartExam(sets, attempts, holdings).execute({
      actor,
      guestId: gid(actor, guestId),
      setId,
    });
  const claim = (accountId: string, guestIds: (string | null)[]) =>
    new ClaimGuestAttempts(attempts, holdings).execute({ accountId, guestIds });
  const owned = () =>
    holdings.all().map((h) => [h.accountId, h.setId, h.scope, h.source, h.sourceRef]);

  beforeEach(() => {
    holdings = new InMemoryHoldingRepository(sets);
  });

  it("應該路人作答認領到帳號時，每套題記一筆 trial 的擁有", async () => {
    const a = await startWith(guest, "s1-public", "browser-A");
    const b = await startWith(guest, "s1-public", "browser-B");
    if (!a.ok || !b.ok) throw new Error("start");
    await claim("student", ["browser-A", "browser-B"]);
    expect(owned()).toEqual([["student", "s1-public", "full", "trial", null]]);
  });

  it("應該認領重試、或已經擁有時不多記", async () => {
    await holdings.grant({
      accountId: "student",
      setId: "s1-public",
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: new Date(),
      maxUses: null,
    });
    const r = await startWith(guest, "s1-public");
    if (!r.ok) throw new Error(r.reason);
    await claim("student", [BROWSER]);
    await claim("student", [BROWSER]);
    expect(owned()).toEqual([["student", "s1-public", "full", "legacy", null]]);
  });

  it("應該沒有作答可認領時不記", async () => {
    await claim("student", [BROWSER, null]);
    expect(holdings.all()).toEqual([]);
  });
});
