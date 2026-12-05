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
});
