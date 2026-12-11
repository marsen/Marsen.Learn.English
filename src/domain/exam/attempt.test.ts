import { describe, it, expect } from "vitest";
import {
  normalizeAnswers,
  ownsAttempt,
  MAX_ANSWER_LENGTH,
  EXAM_GRACE_SECONDS,
  examDeadline,
  isInProgress,
  isPastDeadline,
  setReplacedSince,
  type Attempt,
} from "./attempt";

const attempt = (accountId: string | null, guestId: string | null = null): Attempt => ({
  id: "a",
  setId: "s",
  accountId,
  guestId,
  answers: null,
  result: null,
  startedAt: new Date(),
  submittedAt: null,
});

describe("ownsAttempt", () => {
  it("應該只讓本人動有帳號的作答", () => {
    expect(ownsAttempt(attempt("u1"), { accountId: "u1", guestId: null })).toBe(true);
    expect(ownsAttempt(attempt("u1"), { accountId: "u2", guestId: null })).toBe(false);
    expect(ownsAttempt(attempt("u1"), { accountId: null, guestId: "g1" })).toBe(false);
  });

  it("應該只讓當初那個瀏覽器動路人的作答", () => {
    expect(ownsAttempt(attempt(null, "g1"), { accountId: null, guestId: "g1" })).toBe(
      true,
    );
    expect(ownsAttempt(attempt(null, "g1"), { accountId: null, guestId: "g2" })).toBe(
      false,
    );
    expect(ownsAttempt(attempt(null, "g1"), { accountId: null, guestId: null })).toBe(
      false,
    );
    expect(ownsAttempt(attempt(null, null), { accountId: null, guestId: null })).toBe(
      false,
    );
  });
});

describe("normalizeAnswers", () => {
  it("應該只收這張考卷的題號，沒寫的記成空字串", () => {
    expect(normalizeAnswers({ q01: " 52 ", q99: "x", q02: 3 }, ["q01", "q02"])).toEqual({
      q01: "52",
      q02: "",
    });
  });

  it("應該截斷過長的答案", () => {
    const long = "a".repeat(MAX_ANSWER_LENGTH + 10);
    expect(normalizeAnswers({ q01: long }, ["q01"]).q01).toHaveLength(MAX_ANSWER_LENGTH);
  });
});

describe("examDeadline", () => {
  const start = new Date("2026-12-01T10:00:00Z");

  it("應該是開始時間＋錄音長度＋10 分鐘", () => {
    expect(EXAM_GRACE_SECONDS).toBe(600);
    expect(examDeadline(start, 396.2).toISOString()).toBe("2026-12-01T10:16:36.200Z");
  });

  it("應該在期限內（含剛好到期限）不算超時，過了才算", () => {
    const deadline = examDeadline(start, 300);
    expect(isPastDeadline(start, 300, new Date(start.getTime() + 60_000))).toBe(false);
    expect(isPastDeadline(start, 300, deadline)).toBe(false);
    expect(isPastDeadline(start, 300, new Date(deadline.getTime() + 1))).toBe(true);
  });

  it("應該在錄音長度是 0 或負數時不套期限", () => {
    const muchLater = new Date(start.getTime() + 3 * 24 * 3600 * 1000);
    expect(isPastDeadline(start, 0, muchLater)).toBe(false);
    expect(isPastDeadline(start, -5, muchLater)).toBe(false);
    expect(isPastDeadline(start, Number.NaN, muchLater)).toBe(false);
  });
});

describe("isInProgress", () => {
  const start = new Date("2026-12-01T10:00:00Z");
  const deadline = examDeadline(start, 300);
  const open = { startedAt: start, submittedAt: null };

  it("應該在還沒交卷、期限內（含剛好到期限）算還在考", () => {
    expect(isInProgress(open, 300, new Date(start.getTime() + 60_000))).toBe(true);
    expect(isInProgress(open, 300, deadline)).toBe(true);
  });

  it("應該在過了期限或已交卷時不算還在考", () => {
    expect(isInProgress(open, 300, new Date(deadline.getTime() + 1))).toBe(false);
    expect(isInProgress({ startedAt: start, submittedAt: start }, 300, start)).toBe(
      false,
    );
  });
});

describe("setReplacedSince", () => {
  const started = { startedAt: new Date("2026-12-01T10:00:00Z") };
  it("開始作答之後題組才上傳（覆蓋）就算換過", () => {
    expect(setReplacedSince(started, new Date("2026-12-02T00:00:00Z"))).toBe(true);
  });
  it("題組在開始作答之前上傳就沒換過", () => {
    expect(setReplacedSince(started, new Date("2026-11-30T00:00:00Z"))).toBe(false);
  });
});
