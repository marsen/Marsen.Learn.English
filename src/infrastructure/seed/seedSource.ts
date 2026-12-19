import { existsSync } from "node:fs";
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import type { Account } from "@/domain/account/account";
import { UploadExamSet } from "@/application/examSet/uploadExamSet";
import { NodeSha256 } from "@/infrastructure/crypto/nodeSha256";
import { InMemoryAttemptRepository } from "@/infrastructure/persistence/inMemoryAttemptRepository";
import { InMemoryExamSetRepository } from "@/infrastructure/persistence/inMemoryExamSetRepository";
import { InMemoryAudioStorage } from "@/infrastructure/storage/inMemoryAudioStorage";
import type { SeedCandidate } from "./seedPlan";

/**
 * dev 種子資料（#384）的考卷來源：出題工具 results 底下打包好的完整考卷
 * `<results>/out/exams/<編號>/{set.json,audio.mp3}`。只讀，不改、不搬。
 */

/** 打包好的考卷放在 results 底下的這裡 */
export const EXAMS_SUBDIR = join("out", "exams");

const dryRunActor: Account = {
  id: "00000000-0000-0000-0000-000000000000",
  email: "seed-dry-run@example.com",
  roles: ["admin"],
  createdAt: new Date(0),
};

export type SeedFiles = { setJsonText: string; audio: Uint8Array };

/** 讀一份考卷的兩個檔 */
export async function readExamFiles(dir: string): Promise<SeedFiles> {
  const [setJsonText, audio] = await Promise.all([
    readFile(join(dir, "set.json"), "utf8"),
    readFile(join(dir, "audio.mp3")),
  ]);
  return { setJsonText, audio: new Uint8Array(audio) };
}

/** 用跟上傳一樣的檢查跑一次（記憶體 repository＋記憶體儲存），回傳問題（空＝合格） */
export async function dryRunUpload(files: SeedFiles): Promise<string[]> {
  const r = await new UploadExamSet(
    new InMemoryExamSetRepository(),
    new InMemoryAttemptRepository(),
    new InMemoryAudioStorage(),
    new NodeSha256(),
    1,
  ).execute({ actor: dryRunActor, ...files });
  return r.ok ? [] : r.problems.map((p) => JSON.stringify(p));
}

/**
 * 找出 results 底下所有打包好的考卷，每份跑一次上傳檢查。
 * 資料夾不存在回 ok: false（呼叫端印路徑、中止，還沒連資料庫）。
 */
export async function loadCandidates(
  resultsDir: string,
): Promise<{ ok: true; candidates: SeedCandidate[] } | { ok: false; reason: string }> {
  const examsDir = join(resultsDir, EXAMS_SUBDIR);
  if (!existsSync(examsDir))
    return {
      ok: false,
      reason: `找不到考卷資料夾 ${examsDir}（SEED_QG_RESULTS 沒設時用平常目錄的 generator/results）`,
    };
  const names = (await readdir(examsDir, { withFileTypes: true }))
    .filter((d) => d.isDirectory())
    .map((d) => d.name)
    .sort();
  const candidates: SeedCandidate[] = [];
  for (const name of names) {
    const dir = join(examsDir, name);
    const missing = ["set.json", "audio.mp3"].filter((f) => !existsSync(join(dir, f)));
    if (missing.length > 0) {
      candidates.push({
        dir,
        setId: name,
        title: name,
        problems: [`缺 ${missing.join("、")}`],
      });
      continue;
    }
    const files = await readExamFiles(dir);
    let head: { set_id?: unknown; title?: unknown } = {};
    try {
      head = JSON.parse(files.setJsonText);
    } catch {
      // 格式錯誤交給上傳檢查回報（invalidJson）
    }
    candidates.push({
      dir,
      setId: typeof head.set_id === "string" ? head.set_id : name,
      title: typeof head.title === "string" ? head.title : name,
      problems: await dryRunUpload(files),
    });
  }
  return { ok: true, candidates };
}
