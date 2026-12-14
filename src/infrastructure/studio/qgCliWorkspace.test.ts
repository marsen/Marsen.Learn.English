import { describe, expect, it } from "vitest";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { QgCliWorkspace, isInside } from "./qgCliWorkspace";

describe("isInside", () => {
  it("應該只認得底下的檔案，../ 跑出去的不算", () => {
    expect(isInside("/r/audio/takes", "/r/audio/takes/t1-1/2.wav")).toBe(true);
    expect(isInside("/r/audio/takes", "/r/audio/takes/../full.mp3")).toBe(false);
    expect(isInside("/r/audio/takes", "/etc/passwd")).toBe(false);
    expect(isInside("/r/audio/takes", "/r/audio/takes")).toBe(false);
  });
});

describe("QgCliWorkspace 讀錄音", () => {
  const root = mkdtempSync(path.join(tmpdir(), "studio-"));
  const results = path.join(root, "results");
  const gen = path.join(root, "generator");
  const audio = path.join(results, "sets", "s1-x-0001", "audio");
  mkdirSync(path.join(audio, "takes", "t1-1"), { recursive: true });
  mkdirSync(path.join(gen, "speech", "mixed", "slice_cache"), { recursive: true });
  writeFileSync(path.join(audio, "full.mp3"), "mp3");
  writeFileSync(path.join(audio, "takes", "t1-1", "2.wav"), "wav2");
  writeFileSync(path.join(root, "secret.txt"), "secret");
  writeFileSync(
    path.join(audio, "takes.json"),
    JSON.stringify({
      slices: [
        {
          id: "t1-1",
          takes: [
            { n: 1, key: "abcdef0123456789", file: null },
            { n: 2, key: "k", file: "takes/t1-1/2.wav" },
            { n: 3, key: "k", file: "../../../../secret.txt" },
            { n: 4, key: "../../../secret", file: null },
          ],
        },
      ],
    }),
  );
  const exam = path.join(results, "exams", "12345678");
  mkdirSync(exam, { recursive: true });
  writeFileSync(
    path.join(exam, "exam.json"),
    JSON.stringify({
      sections: [
        { section: 1, set_dir: "/another/machine/s1-x-0001" },
        { section: 2, set_dir: "/x/../../../etc" },
      ],
    }),
  );
  const ws = new QgCliWorkspace(results, gen);

  it("應該讀得到出題資料夾、整段錄音、重錄過的版本", async () => {
    expect(await ws.isReady()).toBe(true);
    expect(new TextDecoder().decode((await ws.setAudio("s1-x-0001")) ?? undefined)).toBe(
      "mp3",
    );
    const t = await ws.takeAudio("s1-x-0001", "t1-1", 2);
    expect(t && new TextDecoder().decode(t.bytes)).toBe("wav2");
  });

  it("應該拒絕資料夾以外的路徑，快取不在就是沒有", async () => {
    expect(await ws.takeAudio("s1-x-0001", "t1-1", 3)).toBeNull();
    expect(await ws.takeAudio("s1-x-0001", "t1-1", 4)).toBeNull();
    expect(await ws.takeAudio("s1-x-0001", "t1-1", 1)).toBeNull();
    expect(await ws.takeAudio("s1-x-0001", "t9-1", 1)).toBeNull();
    expect(await ws.setAudio("s1-none-0001")).toBeNull();
  });

  it("應該讓完整考卷的片段（s1-t1-1）讀到那一段題組的版本，只認出題資料夾裡同名的題組", async () => {
    const t = await ws.takeAudio("12345678", "s1-t1-1", 2);
    expect(t && new TextDecoder().decode(t.bytes)).toBe("wav2");
    expect(await ws.takeAudio("12345678", "s2-t1-1", 2)).toBeNull();
    expect(await ws.takeAudio("12345678", "t1-1", 2)).toBeNull();
  });

  it("應該在資料夾不是出題資料夾時說還沒準備好", async () => {
    expect(await new QgCliWorkspace(root, gen).isReady()).toBe(false);
  });

  it("應該找出用到這套題組的完整考卷（照 exam.json 的題組資料夾名稱），exam.json 壞掉的跳過", async () => {
    const other = path.join(results, "exams", "87654321");
    mkdirSync(other, { recursive: true });
    writeFileSync(
      path.join(other, "exam.json"),
      JSON.stringify({ sections: [{ section: 1, set_dir: "/m/s1-y-0002" }] }),
    );
    const broken = path.join(results, "exams", "11112222");
    mkdirSync(broken, { recursive: true });
    writeFileSync(path.join(broken, "exam.json"), "{ not json");
    mkdirSync(path.join(results, "exams", "33334444"), { recursive: true });
    expect(await ws.examsUsing("s1-x-0001")).toEqual(["12345678"]);
    expect(await ws.examsUsing("s1-y-0002")).toEqual(["87654321"]);
    expect(await ws.examsUsing("s1-none-0001")).toEqual([]);
    expect(await new QgCliWorkspace(root, gen).examsUsing("s1-x-0001")).toEqual([]);
  });
});

/** 照 numpy 1.0 格式做一個 float32 的 .npy（同 npyWav.test.ts） */
function npy(values: number[]): Uint8Array {
  let header = `{'descr': '<f4', 'fortran_order': False, 'shape': (${values.length},), }`;
  header += " ".repeat(64 - ((10 + header.length + 1) % 64)) + "\n";
  const out = new Uint8Array(10 + header.length + values.length * 4);
  out.set([0x93, ..."NUMPY".split("").map((c) => c.charCodeAt(0)), 1, 0], 0);
  new DataView(out.buffer).setUint16(8, header.length, true);
  out.set(new TextEncoder().encode(header), 10);
  values.forEach((x, i) =>
    new DataView(out.buffer).setFloat32(10 + header.length + i * 4, x, true),
  );
  return out;
}

describe("QgCliWorkspace 讀錄音（#330 片段放在題組資料夾）", () => {
  const root = mkdtempSync(path.join(tmpdir(), "studio330-"));
  const results = path.join(root, "results");
  const gen = path.join(root, "generator");
  const audio = path.join(results, "sets", "s1-x-0001", "audio");
  const mixed = path.join(gen, "speech", "mixed");
  mkdirSync(path.join(audio, "takes", "t1-1"), { recursive: true });
  mkdirSync(path.join(mixed, "announce_cache"), { recursive: true });
  mkdirSync(path.join(mixed, "slice_cache"), { recursive: true });
  writeFileSync(path.join(audio, "takes", "t1-1", "1.npy"), npy([0, 0.5, -0.5]));
  writeFileSync(path.join(audio, "takes", "t1-1", "1.wav"), "old wav copy");
  writeFileSync(path.join(mixed, "announce_cache", "aaaaaaaaaaaaaaaa.npy"), npy([0, 0]));
  writeFileSync(path.join(mixed, "slice_cache", "bbbbbbbbbbbbbbbb.npy"), npy([0]));
  writeFileSync(
    path.join(audio, "takes.json"),
    JSON.stringify({
      slices: [
        {
          id: "intro-1",
          kind: "announce",
          takes: [{ n: 1, key: "aaaaaaaaaaaaaaaa", file: null }],
        },
        {
          id: "t1-1",
          kind: "say",
          takes: [
            { n: 1, key: "cccccccccccccccc", file: "takes/t1-1/1.npy" },
            { n: 2, key: "bbbbbbbbbbbbbbbb", file: null },
            { n: 3, key: "cccccccccccccccc", file: "takes/t1-1/3.npy" },
          ],
        },
        {
          id: "t2-1",
          kind: "say",
          takes: [{ n: 1, key: "aaaaaaaaaaaaaaaa", file: null }],
        },
      ],
    }),
  );
  const ws = new QgCliWorkspace(results, gen);
  const samples = (t: { bytes: Uint8Array } | null) => t && (t.bytes.length - 44) / 2;

  it("應該讀題組資料夾裡的 .npy（轉成 wav）", async () => {
    const t = await ws.takeAudio("s1-x-0001", "t1-1", 1);
    expect(t?.contentType).toBe("audio/wav");
    expect(samples(t)).toBe(3);
    expect(await ws.takeAudio("s1-x-0001", "t1-1", 3)).toBeNull();
  });

  it("應該讀試聽錄音（#327，audio/auditions/<聲音>.npy）：完整考卷帶段，其他位置不讀", async () => {
    mkdirSync(path.join(audio, "auditions"), { recursive: true });
    writeFileSync(
      path.join(audio, "auditions", "breeze-x-1.npy"),
      npy([0, 0.1, 0.2, 0.3]),
    );
    const exam = path.join(results, "exams", "12345678");
    mkdirSync(exam, { recursive: true });
    writeFileSync(
      path.join(exam, "exam.json"),
      JSON.stringify({ sections: [{ section: 1, set_dir: "/elsewhere/s1-x-0001" }] }),
    );
    expect(samples(await ws.auditionAudio("s1-x-0001", "breeze-x-1"))).toBe(4);
    expect(samples(await ws.auditionAudio("12345678", "s1-breeze-x-1"))).toBe(4);
    expect(await ws.auditionAudio("12345678", "s2-breeze-x-1")).toBeNull();
    expect(await ws.auditionAudio("s1-x-0001", "breeze-x-2")).toBeNull();
    expect(await ws.auditionAudio("s1-x-0001", "../takes/t1-1/1")).toBeNull();
  });

  it("應該讓旁白讀共用的 announce_cache，搬移前的版本讀舊共用池；對話不讀旁白的共用池", async () => {
    expect(samples(await ws.takeAudio("s1-x-0001", "intro-1", 1))).toBe(2);
    expect(samples(await ws.takeAudio("s1-x-0001", "t1-1", 2))).toBe(1);
    expect(await ws.takeAudio("s1-x-0001", "t2-1", 1)).toBeNull();
  });
});
