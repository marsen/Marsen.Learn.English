import { describe, it, expect } from "vitest";
import {
  normalizeAnswers,
  ownsAttempt,
  MAX_ANSWER_LENGTH,
  EXAM_GRACE_SECONDS,
  examDeadline,
  isPastDeadline,
  latestSubmitted,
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

describe("latestSubmitted", () => {
  const at = (minute: number) => new Date(Date.UTC(2026, 0, 1, 0, minute));
  const a = (id: string, started: number, submitted: number | null): Attempt => ({
    id,
    setId: "s",
    accountId: "u1",
    guestId: null,
    answers: null,
    result: null,
    startedAt: at(started),
    submittedAt: submitted === null ? null : at(submitted),
  });

  it("應該挑最近交卷的那份，跳過還沒交卷的", () => {
    const r = latestSubmitted([a("c", 50, null), a("b", 10, 30), a("a", 0, 40)]);
    expect(r?.id).toBe("a");
  });

  it("應該在都沒交卷或沒有作答時回 null", () => {
    expect(latestSubmitted([a("c", 50, null)])).toBeNull();
    expect(latestSubmitted([])).toBeNull();
  });
});
