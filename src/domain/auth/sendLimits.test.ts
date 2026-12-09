import { describe, it, expect } from "vitest";
import {
  alertThresholdReached,
  sendBlockReason,
  DAILY_SIGNUP_CUTOFF,
  type SendFacts,
  type SendLimits,
} from "./sendLimits";

/** 正式環境的值 */
const limits: SendLimits = {
  emailCooldownSeconds: 60,
  emailMaxPerHour: 5,
  ipMaxPerHour: 20,
};
const EMAIL_MAX_PER_HOUR = limits.emailMaxPerHour;
const IP_MAX_PER_HOUR = limits.ipMaxPerHour;

const now = new Date("2026-10-20T12:00:00Z");
const ok: SendFacts = {
  now,
  lastSentToEmail: null,
  emailSentLastHour: 0,
  ipSentLastHour: 0,
  sentLastDay: 0,
  hasAccount: false,
};
const ago = (s: number) => new Date(now.getTime() - s * 1000);

describe("sendBlockReason", () => {
  it("應該允許第一次申請", () => {
    expect(sendBlockReason(ok, limits)).toBeNull();
  });

  it("應該要同一個 email 兩封至少隔 60 秒", () => {
    expect(sendBlockReason({ ...ok, lastSentToEmail: ago(30) }, limits)).toEqual({
      code: "cooldown",
      seconds: 30,
    });
    expect(sendBlockReason({ ...ok, lastSentToEmail: ago(60) }, limits)).toBeNull();
  });

  it("應該擋下同一個 email 每小時超過 5 封", () => {
    expect(
      sendBlockReason({ ...ok, emailSentLastHour: EMAIL_MAX_PER_HOUR - 1 }, limits),
    ).toBeNull();
    expect(
      sendBlockReason({ ...ok, emailSentLastHour: EMAIL_MAX_PER_HOUR }, limits),
    ).toEqual({
      code: "emailHourlyLimit",
    });
  });

  it("應該擋下同一個 IP 每小時超過 20 封；不知道 IP 時不檢查", () => {
    expect(
      sendBlockReason({ ...ok, ipSentLastHour: IP_MAX_PER_HOUR - 1 }, limits),
    ).toBeNull();
    expect(sendBlockReason({ ...ok, ipSentLastHour: IP_MAX_PER_HOUR }, limits)).toEqual({
      code: "ipHourlyLimit",
    });
    expect(sendBlockReason({ ...ok, ipSentLastHour: null }, limits)).toBeNull();
  });

  it("應該在全站 24 小時達 95 封時只擋新 email，已有帳號照常寄", () => {
    expect(
      sendBlockReason({ ...ok, sentLastDay: DAILY_SIGNUP_CUTOFF - 1 }, limits),
    ).toBeNull();
    expect(sendBlockReason({ ...ok, sentLastDay: DAILY_SIGNUP_CUTOFF }, limits)).toEqual({
      code: "signupsFull",
    });
    expect(
      sendBlockReason(
        { ...ok, sentLastDay: DAILY_SIGNUP_CUTOFF, hasAccount: true },
        limits,
      ),
    ).toBeNull();
  });
});

describe("sendBlockReason 的上限由外層決定", () => {
  const loose: SendLimits = {
    emailCooldownSeconds: 1,
    emailMaxPerHour: 500,
    ipMaxPerHour: 2000,
  };

  it("應該照傳入的冷卻秒數擋", () => {
    expect(sendBlockReason({ ...ok, lastSentToEmail: ago(0.5) }, loose)).toEqual({
      code: "cooldown",
      seconds: 1,
    });
    expect(sendBlockReason({ ...ok, lastSentToEmail: ago(1) }, loose)).toBeNull();
  });

  it("應該照傳入的每小時上限擋", () => {
    expect(sendBlockReason({ ...ok, emailSentLastHour: 499 }, loose)).toBeNull();
    expect(sendBlockReason({ ...ok, emailSentLastHour: 500 }, loose)).toEqual({
      code: "emailHourlyLimit",
    });
    expect(sendBlockReason({ ...ok, ipSentLastHour: 1999 }, loose)).toBeNull();
    expect(sendBlockReason({ ...ok, ipSentLastHour: 2000 }, loose)).toEqual({
      code: "ipHourlyLimit",
    });
  });
});

describe("alertThresholdReached", () => {
  it("應該只在剛好 50、80 封時通知", () => {
    expect(alertThresholdReached(49)).toBeNull();
    expect(alertThresholdReached(50)).toBe(50);
    expect(alertThresholdReached(51)).toBeNull();
    expect(alertThresholdReached(80)).toBe(80);
    expect(alertThresholdReached(81)).toBeNull();
  });
});
