// 讀 dev 的設定檔（同 pnpm db:seed）：E2E_ENV_DIR 有設就只讀那裡，沒設就先找這個目錄、再找平常目錄。只印檔案路徑。
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { readEnvFiles } from "../e2e/envFiles.mjs";
import type { DevEnvFiles } from "./cleanupTarget.mjs";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

export function readDevEnvFiles(tag: string): DevEnvFiles {
  const envDir = process.env.E2E_ENV_DIR;
  const files = envDir ? readEnvFiles(envDir, null) : readEnvFiles(root);
  console.log(`[${tag}] 設定：${files.localPath ?? "（找不到 .env.local）"}`);
  console.log(`[${tag}] 覆蓋：${files.e2ePath ?? "（找不到 .env.e2e.local）"}`);
  return files;
}
