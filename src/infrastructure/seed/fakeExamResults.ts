import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { EXAMS_SUBDIR } from "./seedSource";

/**
 * 測試用：在暫存資料夾做一個假的出題工具 results（只給測試用，不讀 Marsen 的資料夾）。
 * 每份考卷是 tests/fixtures/exam.sample.json（四段 40 題）換編號、標題，錄音換成小的假檔、雜湊對得上。
 */
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../tests/fixtures/exam.sample.json", import.meta.url),
    "utf8",
  ),
);

export type FakeExam = { setId: string; title: string; broken?: "audio" | "noAudio" };

export function makeFakeResults(exams: FakeExam[]): string {
  const root = mkdtempSync(join(tmpdir(), "seed-results-"));
  const sha256 = new NodeSha256();
  for (const [i, e] of exams.entries()) {
    const dir = join(root, EXAMS_SUBDIR, e.setId);
    mkdirSync(dir, { recursive: true });
    const audio = new Uint8Array(20_000).map((_, k) => (k + i) % 251);
    const b = structuredClone(fixture);
    b.set_id = e.setId;
    b.title = e.title;
    b.audio = { ...b.audio, bytes: audio.byteLength, sha256: sha256.hex(audio) };
    writeFileSync(join(dir, "set.json"), JSON.stringify(b));
    if (e.broken === "noAudio") continue;
    // 錄音跟 set.json 宣告的不一樣：上傳檢查不會過
    writeFileSync(join(dir, "audio.mp3"), e.broken === "audio" ? audio.slice(1) : audio);
  }
  return root;
}

/** Test 001～Test 00n，編號 9000000k */
export const fakeTests = (n: number): FakeExam[] =>
  Array.from({ length: n }, (_, i) => ({
    setId: `9000000${i + 1}`,
    title: `Test ${String(i + 1).padStart(3, "0")}`,
  }));
