import { spawn } from "node:child_process";
import { copyFile, mkdir, stat } from "node:fs/promises";
import path from "node:path";
import type { SetExporter } from "@/application/studio/ports";

/**
 * 匯出到本機資料夾（#328）：目的資料夾由設定 STUDIO_EXPORT_DIR 指定（不自己建，找不到就明講），
 * 每次在底下開一個新資料夾；打開 Finder 用 macOS 的 `open`，其他系統不開。
 */
export class FolderSetExporter implements SetExporter {
  constructor(
    readonly location: string,
    private readonly platform: NodeJS.Platform = process.platform,
  ) {}

  async isReady(): Promise<boolean> {
    return stat(this.location).then(
      (s) => s.isDirectory(),
      () => false,
    );
  }

  async makeFolder(name: string): Promise<string> {
    const folder = path.join(
      /*turbopackIgnore: true*/ this.location,
      path.basename(name),
    );
    // 不加 recursive：同名資料夾已經在就失敗，不會蓋掉上一次匯出的
    await mkdir(folder);
    return folder;
  }

  async copy(files: string[], folder: string, sub: string): Promise<void> {
    const dir = path.join(/*turbopackIgnore: true*/ folder, path.basename(sub));
    await mkdir(dir);
    for (const f of files)
      await copyFile(f, path.join(/*turbopackIgnore: true*/ dir, path.basename(f)));
  }

  reveal(folder: string): Promise<boolean> {
    if (this.platform !== "darwin") return Promise.resolve(false);
    return new Promise((resolve) => {
      const child = spawn("open", [folder], { stdio: "ignore" });
      // 打不開（沒有 open 指令）是已知的情況：檔案已經匯出了，畫面改成只顯示位置
      child.on("error", () => resolve(false));
      child.on("close", (code) => resolve(code === 0));
    });
  }
}
