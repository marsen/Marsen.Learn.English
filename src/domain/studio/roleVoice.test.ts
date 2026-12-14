import { describe, expect, it } from "vitest";
import {
  auditionKey,
  candidateState,
  isRole,
  roleKey,
  type VoiceCandidate,
} from "./roleVoice";

const c = (over: Partial<VoiceCandidate>): VoiceCandidate => ({
  id: "breeze-gb-m-middle-1",
  engine: "breeze",
  canSpell: true,
  spellChecked: true,
  current: false,
  toRecord: 12,
  audition: false,
  ...over,
});

describe("整個角色換聲音（#327）", () => {
  it("角色只認 A、B", () => {
    expect(isRole("A")).toBe(true);
    expect(isRole("B")).toBe(true);
    expect(isRole("C")).toBe(false);
    expect(isRole("a")).toBe(false);
    expect(isRole(undefined)).toBe(false);
  });

  it("候選的狀態：目前的聲音、錄過（換回來不用重錄）、換上要重錄", () => {
    expect(candidateState(c({ current: true, toRecord: 0 }))).toBe("current");
    expect(candidateState(c({ toRecord: 0 }))).toBe("recorded");
    expect(candidateState(c({ toRecord: 3 }))).toBe("record");
  });

  it("完整考卷的試聽、角色代號帶段，單一題組不帶", () => {
    expect(auditionKey(null, "higgs-us-f-old-1")).toBe("higgs-us-f-old-1");
    expect(auditionKey(3, "higgs-us-f-old-1")).toBe("s3-higgs-us-f-old-1");
    expect(roleKey({ section: null, role: "B" })).toBe("B");
    expect(roleKey({ section: 2, role: "A" })).toBe("s2-A");
  });
});
