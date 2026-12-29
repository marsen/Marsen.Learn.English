import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AudioSource } from "@/application/examSet/getExamSetAudio";

const m = vi.hoisted(() => ({
  actor: null as { id: string } | null,
  execute: vi.fn(),
}));
vi.mock("@/infrastructure/auth/currentAccount", () => ({
  getCurrentAccount: async () => m.actor,
}));
vi.mock("@/infrastructure/auth/guestKey", () => ({ readGuestId: async () => "g1" }));
vi.mock("@/infrastructure/auth/audioRequester", () => ({
  audioRequester: async (actor: { id: string } | null) =>
    actor ? `account:${actor.id}` : "guest:g1",
}));
vi.mock("@/infrastructure/di/examSetContainer", () => ({
  getResultAudio: () => ({ execute: m.execute }),
}));

import { GET } from "./route";

const get = (source: AudioSource | null) => {
  m.execute.mockResolvedValue(source);
  return GET(new Request("http://localhost:3100/exam/result/a1/audio"), {
    params: Promise.resolve({ attemptId: "a1" }),
  });
};

beforeEach(() => {
  vi.clearAllMocks();
  m.actor = { id: "u1" };
});

describe("GET /exam/result/<作答>/audio", () => {
  it("應該轉到錄音網址，轉址不快取（網址會過期）", async () => {
    const res = await get({ kind: "url", url: "https://cdn.example/a.mp3?sig=1" });
    expect(res.status).toBe(302);
    expect(res.headers.get("location")).toBe("https://cdn.example/a.mp3?sig=1");
    expect(res.headers.get("cache-control")).toContain("no-store");
    expect(m.execute).toHaveBeenCalledWith({
      actor: m.actor,
      guestId: null,
      attemptId: "a1",
      requester: "account:u1",
    });
  });

  it("應該在不能聽時一律 404，不說原因", async () => {
    m.actor = null;
    const res = await get(null);
    expect(res.status).toBe(404);
    expect(await res.text()).toBe("Not found");
    expect(m.execute).toHaveBeenCalledWith(
      expect.objectContaining({ actor: null, guestId: "g1" }),
    );
  });

  it("應該在拿太多次時回 429", async () => {
    expect((await get({ kind: "limited" })).status).toBe(429);
  });
});
