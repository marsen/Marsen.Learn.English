import { describe, it, expect } from "vitest";
import { GRANT_SOURCES, HOLDING_SOURCES } from "@/domain/collection/holding";
import { LOCALES } from "@/domain/i18n/locale";
import en from "../../../messages/en.json";
import zh from "../../../messages/zh-TW.json";

/** 每種語言的翻譯檔；加語言時型別會要求補上 */
const MESSAGES: Record<(typeof LOCALES)[number], typeof zh> = { "zh-TW": zh, en };

describe("考卷出處的文字（#385）", () => {
  it.each(LOCALES.flatMap((l) => HOLDING_SOURCES.map((s) => [l, s] as const)))(
    "應該在 %s 有 %s 的文字",
    (locale, source) => {
      const texts: Record<string, string> = MESSAGES[locale].examSet.holdingSource;
      expect(texts[source]?.trim()).toBeTruthy();
    },
  );

  it("應該照定案的用字", () => {
    expect(zh.examSet.holdingSource).toEqual({
      signup: "註冊送",
      weekly: "每週送",
      perfect: "滿分送",
      invited: "受邀註冊送",
      invite: "邀請朋友送",
      legacy: "原有考卷",
      trial: "試考帶入",
    });
    expect(en.examSet.holdingSource).toEqual({
      signup: "Sign-up gift",
      weekly: "Weekly gift",
      perfect: "Perfect score gift",
      invited: "Invited sign-up gift",
      invite: "Friend invite gift",
      legacy: "Already yours",
      trial: "From your trial",
    });
  });

  it("應該讓發放規則的來源都不包含 legacy、trial（「新」的範圍不變）", () => {
    expect([...GRANT_SOURCES]).toEqual([
      "signup",
      "weekly",
      "perfect",
      "invited",
      "invite",
    ]);
  });
});
