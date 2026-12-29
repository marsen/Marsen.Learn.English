import { describe, it, expect, beforeEach, vi } from "vitest";
import { readFileSync } from "node:fs";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { ReviewExamSet } from "@/application/examSet/reviewExamSet";
import { SetExamAccess } from "@/application/examSet/setExamAccess";
import { GetExamSetForReview } from "@/application/examSet/getExamSetForReview";
import { StartExam } from "./startExam";
import { ListAvailableExams } from "./listAvailableExams";
import { SubmitExam } from "./submitExam";
import { GetAttemptResult } from "./getAttemptResult";
import { ListMyAttempts } from "./listMyAttempts";
import { GetStudentDashboard } from "@/application/dashboard/studentDashboard";
import type { Account } from "@/domain/account/account";
import type { Role } from "@/domain/account/role";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { verdictsFor } from "../../../tests/reviewVerdicts";
import { InMemoryHoldingRepository } from "@/infrastructure/persistence/inMemoryHoldingRepository";
import { InMemoryInviteRepository } from "@/infrastructure/persistence/inMemoryInviteRepository";
import { GrantHoldings } from "@/application/collection/grantHoldings";
import { RewardFirstPerfect } from "@/application/collection/rewardFirstPerfect";
import { PerfectGrantNotice } from "@/application/collection/perfectGrantNotice";
import type { ExamSet } from "@/domain/examSet/examSet";

/** 下架後多久才能覆蓋（#364；正式環境由 SET_UNLIST_WAIT_SECONDS 設定） */
const UNLIST_WAIT_MS = 60 * 60 * 1000;

// 完整考卷（出題工具實際產出的 s1-tour-0002，四段 40 題）走完：上傳 → 審稿 → 考試 → 批改 → 成績
const sha256 = new NodeSha256();
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/exam.sample.json", import.meta.url),
    "utf8",
  ),
);
const SET_ID = "s1-tour-0002";

const account = (id: string, roles: Role[]): Account => ({
  id,
  email: `${id}@marsen.me`,
  roles,
  createdAt: new Date(),
});
const admin = account("admin", ["admin"]);
const teacher = account("teacher", ["teacher"]);
const student = account("student", ["student"]);

/** 標準答案（題號 → 答案）直接從 fixture 拿 */
const key: Record<string, string> = Object.fromEntries(
  fixture.sections.flatMap(
    (s: { answers: { answers: { question_id: string; answer: string }[] } }) =>
      s.answers.answers.map((a) => [a.question_id, a.answer]),
  ),
);
const ids = Object.keys(key);

let sets: InMemoryExamSetRepository;
let attempts: InMemoryAttemptRepository;
let holdings: InMemoryHoldingRepository;

/** 學生擁有目前所有題組（#370 起要擁有才能考；像 migration 補發的 legacy） */
async function studentOwnsAll() {
  for (const set of await sets.list())
    await holdings.grant({
      accountId: student.id,
      setId: set.setId,
      scope: "full",
      source: "legacy",
      sourceRef: null,
      acquiredAt: new Date(0),
      maxUses: null,
    });
}

const grants = () =>
  new GrantHoldings(
    holdings,
    { signupCount: 3, inviteMax: 5 },
    new InMemoryInviteRepository(),
  );
const listExams = () => new ListAvailableExams(sets, attempts, holdings, grants());
const dashboard = (now?: () => Date) =>
  new GetStudentDashboard(sets, attempts, holdings, grants(), now);

beforeEach(async () => {
  sets = new InMemoryExamSetRepository();
  attempts = new InMemoryAttemptRepository();
  holdings = new InMemoryHoldingRepository(sets);
  const audio = new Uint8Array(20_000).map((_, i) => i % 251);
  const b = structuredClone(fixture);
  b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
  const up = await new UploadExamSet(
    sets,
    attempts,
    new InMemoryAudioStorage(),
    sha256,
    UNLIST_WAIT_MS,
  ).execute({
    actor: admin,
    setJsonText: JSON.stringify(b),
    audio,
  });
  if (!up.ok) throw new Error(JSON.stringify(up.problems));
});

describe("完整考卷：審稿", () => {
  it("四段 40 題都能判；單選、配對看得到選項、答案、依據", async () => {
    const r = await new GetExamSetForReview(sets).execute({
      actor: teacher,
      setId: SET_ID,
    });
    if (!r.ok) throw new Error(r.reason);
    const qs = r.view.questions;
    expect(qs).toHaveLength(40);
    expect(new Set(qs.map((q) => q.ieltsSection))).toEqual(new Set([1, 2, 3, 4]));
    const q11 = qs.find((q) => q.questionId === "q11")!;
    expect(q11).toMatchObject({
      number: 11,
      ieltsSection: 2,
      answer: "B",
      answerPolicy: "letter",
      label: "Before their first shift, all new volunteers must",
    });
    expect(q11.options?.map((o) => o.key)).toEqual(["A", "B", "C"]);
    expect(q11.note).toBeTruthy();
    expect(q11.evidence?.turn).toMatch(/^s2-t/);
    const q16 = qs.find((q) => q.questionId === "q16")!;
    expect(q16.options).toHaveLength(7);
    expect(q16.label).toBe("Garden team");
    const q31 = qs.find((q) => q.questionId === "q31")!;
    expect(q31).toMatchObject({ number: 31, ieltsSection: 4, options: null });
    expect(r.view.fullPaper?.sections).toHaveLength(4);

    const verdicts = [
      { target: null, ok: true },
      ...ids.map((q) => ({ target: q, ok: true })),
    ];
    expect(
      await new ReviewExamSet(sets).execute({ actor: teacher, setId: SET_ID, verdicts }),
    ).toEqual({ ok: true });
    expect((await sets.findById(SET_ID))?.status).toBe("approved");
  });
});

describe("完整考卷：考試與成績", () => {
  beforeEach(async () => {
    const verdicts = [
      { target: null, ok: true },
      ...ids.map((q) => ({ target: q, ok: true })),
    ];
    await new ReviewExamSet(sets).execute({ actor: teacher, setId: SET_ID, verdicts });
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: SET_ID,
      access: "members",
    });
    await studentOwnsAll();
  });

  it("考卷列表附上四段的標題，不同套分得出來", async () => {
    const [exam] = await listExams().execute({
      actor: student,
    });
    expect(exam.sections).toEqual([
      { section: 1, title: "Tour Booking Form" },
      { section: 2, title: "Community Centre Volunteer Programme" },
      { section: 3, title: "Research Project: Study Spaces on Campus" },
      { section: 4, title: "Roman Concrete" },
    ]);
  });

  it("交卷批改：單選配對只比字母；成績有總分、級分、各段", async () => {
    const started = await new StartExam(sets, attempts, holdings).execute({
      actor: student,
      guestId: null,
      setId: SET_ID,
    });
    if (!started.ok) throw new Error(started.reason);
    expect(started.sheet.fullPaper?.sections).toHaveLength(4);

    // Section 1 全對、Section 2 單選用小寫加空白（算對）、配對全錯、Section 3、4 空白
    const answers: Record<string, string> = {};
    for (const id of ids.slice(0, 10)) answers[id] = key[id];
    for (const id of ids.slice(10, 15)) answers[id] = ` ${key[id].toLowerCase()} `;
    for (const id of ids.slice(15, 20)) answers[id] = key[id] === "A" ? "B" : "A";
    const sub = await new SubmitExam(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: started.sheet.attemptId,
      answers,
    });
    expect(sub).toEqual({ ok: true, overdue: false, attemptId: started.sheet.attemptId });

    const v = await new GetAttemptResult(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: started.sheet.attemptId,
    });
    expect(v?.total).toBe(40);
    expect(v?.score).toBe(15);
    expect(v?.band).toBe(4.5);
    expect(v?.sections).toEqual([
      { section: 1, correct: 10, total: 10 },
      { section: 2, correct: 5, total: 10 },
      { section: 3, correct: 0, total: 10 },
      { section: 4, correct: 0, total: 10 },
    ]);
    expect(v?.results.find((x) => x.questionId === "q31")?.number).toBe(31);
    // 結果卡：單選帶題幹與選項、配對帶整組選項，標出在第幾段
    const q11 = v?.results.find((x) => x.questionId === "q11");
    expect(q11?.section).toBe(2);
    expect(q11?.prompt).toMatchObject({ kind: "choice" });
    expect(q11?.prompt?.kind === "choice" && q11.prompt.options.length).toBeGreaterThan(
      1,
    );
    const q16 = v?.results.find((x) => x.questionId === "q16");
    expect(q16?.prompt).toMatchObject({ kind: "matching" });
  });

  /** 交一張白卷，回傳作答代號 */
  const handIn = async (actor: Account | null, guestId: string | null) => {
    const started = await new StartExam(sets, attempts, holdings).execute({
      actor,
      guestId,
      setId: SET_ID,
    });
    if (!started.ok) throw new Error(started.reason);
    await new SubmitExam(sets, attempts).execute({
      actor,
      guestId,
      attemptId: started.sheet.attemptId,
      answers: {},
    });
    return started.sheet.attemptId;
  };

  it("逐字稿與依據（#336）：學生、老師每題看得到依據那一句和引文", async () => {
    for (const actor of [student, teacher]) {
      const id = await handIn(actor, null);
      const v = await new GetAttemptResult(sets, attempts).execute({
        actor,
        guestId: null,
        attemptId: id,
      });
      const q11 = v?.results.find((x) => x.questionId === "q11");
      expect(q11?.evidence).toMatchObject({ speaker: "A" });
      expect(q11?.evidence?.text).toContain(q11?.evidence?.quote);
      expect(v?.results.every((x) => x.evidence !== null)).toBe(true);
      // 每題都有那句在錄音的起訖（#410）
      const total = fixture.timing.total_seconds;
      for (const x of v?.results ?? []) {
        const clip = x.evidence?.clip;
        expect(clip, x.questionId).toBeTruthy();
        expect(clip!.start).toBeGreaterThanOrEqual(0);
        expect(clip!.end).toBeGreaterThan(clip!.start);
        expect(clip!.end).toBeLessThanOrEqual(total);
      }
    }
  });

  it("逐字稿與依據（#336）：路人沒有，伺服器連私密部分都不讀", async () => {
    await new SetExamAccess(sets).execute({
      actor: admin,
      setId: SET_ID,
      access: "public",
    });
    const id = await handIn(null, "browser-1");
    const findPrivate = vi.spyOn(sets, "findPrivate");
    const v = await new GetAttemptResult(sets, attempts).execute({
      actor: null,
      guestId: "browser-1",
      attemptId: id,
    });
    expect(v?.answerKeyVisible).toBe(false);
    expect(v?.results.every((x) => x.evidence === null && x.expected === null)).toBe(
      true,
    );
    expect(findPrivate).not.toHaveBeenCalled();
    // 整包資料裡沒有句子的位置（#410）
    expect(JSON.stringify(v)).not.toContain("clip");
    // 別人（另一個學生）拿到網址也看不到
    const other = account("student2", ["student"]);
    expect(
      await new GetAttemptResult(sets, attempts).execute({
        actor: other,
        guestId: null,
        attemptId: id,
      }),
    ).toBeNull();
  });

  it("題組刪除後（#345 D3）：成績頁照樣有題目、依據、級分；考試紀錄用原標題、有級分", async () => {
    const started = await new StartExam(sets, attempts, holdings).execute({
      actor: student,
      guestId: null,
      setId: SET_ID,
    });
    if (!started.ok) throw new Error(started.reason);
    const answers = Object.fromEntries(ids.slice(0, 16).map((q) => [q, key[q]]));
    await new SubmitExam(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: started.sheet.attemptId,
      answers,
    });
    await sets.markDeleted(SET_ID, new Date());
    expect(await sets.findById(SET_ID)).toBeNull();

    const v = await new GetAttemptResult(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: started.sheet.attemptId,
    });
    expect(v?.title).toBe(fixture.title);
    expect(v?.band).toBe(5);
    expect(v?.sections).toHaveLength(4);
    expect(v?.results.every((x) => x.prompt !== null && x.evidence !== null)).toBe(true);

    const history = await new ListMyAttempts(sets, attempts).execute({ actor: student });
    expect(history).toEqual([
      expect.objectContaining({ title: fixture.title, score: 16, band: 5 }),
    ]);
    const dash = await dashboard().execute({
      actor: student,
    });
    expect(dash?.recent.map((r) => [r.title, r.band])).toEqual([[fixture.title, 5]]);
  });

  it("同一個 set_id 從 2.x 覆蓋成完整考卷：舊作答的分數不變，不分段、不換算級分", async () => {
    // 舊作答：只有 Section 1 的 10 題（2.x 時交的卷）
    const old = await attempts.create({
      setId: SET_ID,
      accountId: student.id,
      guestId: null,
      // 在完整考卷覆蓋上傳之前開始作答
      startedAt: new Date(0),
    });
    const results = ids.slice(0, 10).map((q, i) => ({
      questionId: q,
      number: i + 1,
      given: "x",
      expected: key[q],
      accepted: [],
      correct: i < 7,
    }));
    await attempts.submit(old.id, {}, { score: 7, total: 10, results }, new Date());
    const v = await new GetAttemptResult(sets, attempts).execute({
      actor: student,
      guestId: null,
      attemptId: old.id,
    });
    expect(v).toMatchObject({ score: 7, total: 10, sections: [], band: null });
    // 題目卷已經換成新的：舊作答的卡片不配新題目
    expect(v?.results.every((x) => x.prompt === null && x.section === null)).toBe(true);
    // 逐字稿也是新的那份：不配依據
    expect(v?.results.every((x) => x.evidence === null)).toBe(true);
  });

  describe("滿分送：交卷那一刻判定（#381）", () => {
    /** 送的那份從這個 repo 的池子挑：多放一份學生沒擁有的會員考卷 gift；考的那份學生已經擁有 */
    async function giftsRepo() {
      const gifts = new InMemoryHoldingRepository({
        list: async () => [
          ...(await sets.list()),
          {
            setId: "gift",
            status: "approved",
            access: "members",
            deletedAt: null,
          } as ExamSet,
        ],
      });
      await gifts.grant({
        accountId: student.id,
        setId: SET_ID,
        scope: "full",
        source: "legacy",
        sourceRef: null,
        acquiredAt: new Date(0),
        maxUses: null,
      });
      return gifts;
    }

    async function takeFull(
      gifts: InMemoryHoldingRepository,
      answers: Record<string, string>,
      now?: () => Date,
    ) {
      const started = await new StartExam(sets, attempts, holdings).execute({
        actor: student,
        guestId: null,
        setId: SET_ID,
      });
      if (!started.ok) throw new Error(started.reason);
      const attemptId = started.sheet.attemptId;
      const submit = new SubmitExam(
        sets,
        attempts,
        now,
        new RewardFirstPerfect(
          sets,
          attempts,
          new GrantHoldings(
            gifts,
            { signupCount: 3, inviteMax: 5 },
            new InMemoryInviteRepository(),
          ),
        ),
      );
      const sub = await submit.execute({
        actor: student,
        guestId: null,
        attemptId,
        answers,
      });
      return { attemptId, sub, submit };
    }

    const seen = (gifts: InMemoryHoldingRepository, attemptId: string) =>
      new PerfectGrantNotice(attempts, gifts).execute({ actor: student, attemptId });

    beforeEach(studentOwnsAll);

    it("AC-1：真的完整考卷交 40/40 → 交卷當下就送 1 份，成績頁顯示；再按一次交卷不會多送", async () => {
      const gifts = await giftsRepo();
      const { attemptId, sub, submit } = await takeFull(gifts, key);
      expect(sub).toEqual({ ok: true, overdue: false, attemptId });
      expect(gifts.all().filter((h) => h.source === "perfect")).toMatchObject([
        { setId: "gift", sourceRef: `set:${SET_ID}#1` },
      ]);
      expect(await seen(gifts, attemptId)).toEqual({ granted: true });
      expect(
        await submit.execute({ actor: student, guestId: null, attemptId, answers: key }),
      ).toEqual({ ok: false, reason: "already_submitted" });
      expect(gifts.all().filter((h) => h.source === "perfect")).toHaveLength(1);
    });

    it("AC-8：發放丟例外 → 交卷照樣成功、成績存好；這次沒送，之後打開成績頁也不補送", async () => {
      const gifts = await giftsRepo();
      const real = gifts.grantRandom.bind(gifts);
      gifts.grantRandom = async () => {
        throw new Error("資料庫連不上");
      };
      const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
      const { attemptId, sub } = await takeFull(gifts, key);
      expect(sub).toEqual({ ok: true, overdue: false, attemptId });
      expect(log).toHaveBeenCalledOnce();
      log.mockRestore();
      const v = await new GetAttemptResult(sets, attempts).execute({
        actor: student,
        guestId: null,
        attemptId,
      });
      expect(v).toMatchObject({ score: 40, total: 40, band: 9 });
      gifts.grantRandom = real;
      expect(await seen(gifts, attemptId)).toEqual({ granted: false });
      expect(gifts.all().filter((h) => h.source === "perfect")).toEqual([]);
    });

    it("超過期限才交（白卷）→ 不判、不送", async () => {
      const gifts = await giftsRepo();
      const late = () => new Date(Date.now() + 24 * 60 * 60 * 1000);
      const { attemptId, sub } = await takeFull(gifts, key, late);
      expect(sub).toEqual({ ok: true, overdue: true, attemptId });
      expect(gifts.all().filter((h) => h.source === "perfect")).toEqual([]);
    });
  });

  describe("考過的紀錄看級分（#337）", () => {
    // 每考一次時間往後一分鐘，交卷先後是固定的（同一毫秒交卷會排不出新舊）
    let minute = 0;
    beforeEach(() => {
      minute = 0;
    });

    /** 考一次：前 correct 題寫對，其他空白（預設考完整考卷） */
    async function take(correct: number, setId = SET_ID, answerKey = key) {
      const at = new Date(Date.UTC(2026, 0, 1, 0, minute++));
      const now = () => at;
      const started = await new StartExam(sets, attempts, holdings, now).execute({
        actor: student,
        guestId: null,
        setId,
      });
      if (!started.ok) throw new Error(started.reason);
      const answers = Object.fromEntries(
        Object.keys(answerKey)
          .slice(0, correct)
          .map((id) => [id, answerKey[id]]),
      );
      await new SubmitExam(sets, attempts, now).execute({
        actor: student,
        guestId: null,
        attemptId: started.sheet.attemptId,
        answers,
      });
    }

    it("考卷清單標出自己考過幾次、最高分和最高級分", async () => {
      await take(15);
      await take(30);
      const [exam] = await listExams().execute({
        actor: student,
      });
      expect(exam.mine).toEqual({ count: 2, bestScore: 30, total: 40, bestBand: 7 });
    });

    it("考卷清單：沒考過、別人、路人都看不到成績", async () => {
      const list = (actor: Account | null) => listExams().execute({ actor });
      expect((await list(student))[0].mine).toBeNull();
      await take(30);
      expect((await list(teacher))[0].mine).toBeNull();
      expect(await list(null)).toEqual([]); // 會員考卷，路人看不到
      await new SetExamAccess(sets).execute({
        actor: admin,
        setId: SET_ID,
        access: "public",
      });
      expect((await list(null))[0].mine).toBeNull();
    });

    it("考試紀錄的每一筆附上級分", async () => {
      await take(23);
      const records = await new ListMyAttempts(sets, attempts).execute({
        actor: student,
      });
      expect(records).toEqual([
        expect.objectContaining({ score: 23, total: 40, band: 6 }),
      ]);
    });

    it("總覽的完整考卷看級分：平均取到 0.5、最高、最近一次", async () => {
      await take(16); // 5
      await take(30); // 7
      await take(23); // 6
      const v = await dashboard(() => new Date(Date.UTC(2026, 0, 2))).execute({
        actor: student,
      });
      expect(v?.fullExams).toEqual({
        count: 3,
        averageBand: 6,
        bestBand: 7,
        latestBand: 6,
      });
      expect(v?.sectionPractice).toBeNull();
      expect(v?.recent.map((r) => r.band)).toEqual([5, 7, 6]);
    });

    it("完整考卷和 Section 1 單段都考過：總覽和清單分開算，不混在一起", async () => {
      // 再上架一張 Section 1 單段（10 題）
      const single = JSON.parse(
        readFileSync(
          new URL("../../../tests/fixtures/set.sample.json", import.meta.url),
          "utf8",
        ),
      );
      const singleKey: Record<string, string> = Object.fromEntries(
        single.answers.answers.map((a: { question_id: string; answer: string }) => [
          a.question_id,
          String(a.answer),
        ]),
      );
      const audio = new Uint8Array(20_000).map((_, i) => (i + 7) % 251);
      single.audio = {
        ...single.audio,
        bytes: audio.byteLength,
        sha256: sha256.hex(audio),
      };
      const up = await new UploadExamSet(
        sets,
        attempts,
        new InMemoryAudioStorage(),
        sha256,
        UNLIST_WAIT_MS,
      ).execute({ actor: admin, setJsonText: JSON.stringify(single), audio });
      if (!up.ok) throw new Error(JSON.stringify(up.problems));
      await new ReviewExamSet(sets).execute({
        actor: teacher,
        setId: single.set_id,
        verdicts: verdictsFor("approved"),
      });
      await new SetExamAccess(sets).execute({
        actor: admin,
        setId: single.set_id,
        access: "members",
      });
      await studentOwnsAll();

      await take(30); // 完整考卷 30 / 40 → 7
      await take(2, single.set_id, singleKey); // 單段 2 / 10
      await take(16); // 完整考卷 16 / 40 → 5
      await take(8, single.set_id, singleKey); // 單段 8 / 10

      const v = await dashboard(() => new Date(Date.UTC(2026, 0, 2))).execute({
        actor: student,
      });
      expect(v?.attemptCount).toBe(4);
      // 完整考卷只看自己兩次的級分（7、5 平均 6），單段的分數不算進來
      expect(v?.fullExams).toEqual({
        count: 2,
        averageBand: 6,
        bestBand: 7,
        latestBand: 5,
      });
      // 單段只算自己兩次（10 / 20 = 50%），完整考卷的 46 / 80 不算進來
      expect(v?.sectionPractice).toEqual({
        count: 2,
        averagePercent: 50,
        latest: { score: 8, total: 10 },
      });
      expect(v?.recent.map((r) => r.band)).toEqual([7, null, 5, null]);

      const list = await listExams().execute({
        actor: student,
      });
      const mine = Object.fromEntries(list.map((e) => [e.setId, e.mine]));
      expect(mine).toEqual({
        [SET_ID]: { count: 2, bestScore: 30, total: 40, bestBand: 7 },
        [single.set_id]: { count: 2, bestScore: 8, total: 10, bestBand: null },
      });
    });
  });
});
