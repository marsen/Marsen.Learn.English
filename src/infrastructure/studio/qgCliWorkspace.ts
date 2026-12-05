import { spawn } from "node:child_process";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { z } from "zod";
import type {
  CommandOutcome,
  QgWorkspace,
  StudioCommand,
  TakeAudio,
} from "@/application/studio/ports";
import { childProcessEnv } from "@/infrastructure/config/env";
import { readNpyFloat32, wavFromFloat32 } from "./npyWav";

type Exec = { code: number; stdout: string; stderr: string };

/** 錄音快取的檔名（雜湊）只能是十六進位，免得被拼成別的路徑 */
const CACHE_KEY = /^[0-9a-f]{8,64}$/;

const takesSchema = z.object({
  slices: z.array(
    z
      .object({
        id: z.string(),
        takes: z.array(
          z
            .object({ n: z.number(), key: z.string(), file: z.string().nullish() })
            .loose(),
        ),
      })
      .loose(),
  ),
});

/** 檔案在 root 底下（不是 root 本身、沒有跑出去） */
export function isInside(root: string, file: string): boolean {
  const rel = path.relative(
    path.resolve(/*turbopackIgnore: true*/ root),
    path.resolve(/*turbopackIgnore: true*/ file),
  );
  return rel !== "" && !rel.startsWith("..") && !path.isAbsolute(rel);
}

async function exists(p: string): Promise<boolean> {
  return stat(p).then(
    () => true,
    () => false,
  );
}

/**
 * 透過命令列呼叫出題工具（`cd generator && uv run python -m src …`），QG_RESULTS 指到出題資料夾。
 * 讀的資料用 `studio`（只讀）；會改資料夾的都是出題工具原本的指令（retake、pick、bundle、listen）。
 */
export class QgCliWorkspace implements QgWorkspace {
  constructor(
    readonly location: string,
    private readonly generatorDir: string,
  ) {}

  async isReady(): Promise<boolean> {
    return stat(path.join(/*turbopackIgnore: true*/ this.location, "sets")).then(
      (s) => s.isDirectory(),
      () => false,
    );
  }

  private exec(args: string[]): Promise<Exec> {
    return new Promise((resolve, reject) => {
      const child = spawn("uv", ["run", "--quiet", "python", "-m", "src", ...args], {
        cwd: this.generatorDir,
        env: childProcessEnv({ QG_RESULTS: this.location }),
      });
      let stdout = "";
      let stderr = "";
      child.stdout.on("data", (d) => (stdout += d));
      child.stderr.on("data", (d) => (stderr += d));
      child.on("error", reject);
      child.on("close", (code) => resolve({ code: code ?? 1, stdout, stderr }));
    });
  }

  /** 只讀的查詢：結束碼不是 0 就是出題工具壞了，交給最終防線 */
  private async json(args: string[]): Promise<unknown> {
    const r = await this.exec(args);
    if (r.code !== 0)
      throw new Error(`出題工具 ${args.join(" ")} 失敗：${r.stderr.trim()}`);
    return JSON.parse(r.stdout);
  }

  list(): Promise<unknown> {
    return this.json(["studio"]);
  }

  async view(id: string): Promise<unknown | null> {
    return (await this.dirOf(id)) ? this.json(["studio", id]) : null;
  }

  /** 題組或完整考卷的工作資料夾 */
  private async dirOf(id: string): Promise<string | null> {
    for (const sub of ["sets", "exams"]) {
      const d = path.join(/*turbopackIgnore: true*/ this.location, sub, id);
      if (isInside(this.location, d) && (await exists(d))) return d;
    }
    return null;
  }

  async run(c: StudioCommand): Promise<CommandOutcome> {
    const d = await this.dirOf(c.id);
    if (!d) return { ok: false, output: `找不到 ${c.id}` };
    const args =
      c.kind === "retake"
        ? ["retake", d, c.slice]
        : c.kind === "pick"
          ? ["pick", d, c.slice, String(c.take)]
          : c.kind === "bundle"
            ? ["bundle", d]
            : ["listen", d, "--text", "claude"];
    const r = await this.exec(args);
    return { ok: r.code === 0, output: [r.stdout, r.stderr].join("\n").trim() };
  }

  async setAudio(id: string): Promise<Uint8Array | null> {
    const d = await this.dirOf(id);
    if (!d) return null;
    const f = path.join(/*turbopackIgnore: true*/ d, "audio", "full.mp3");
    return (await exists(f)) ? new Uint8Array(await readFile(f)) : null;
  }

  async takeAudio(id: string, slice: string, n: number): Promise<TakeAudio | null> {
    const d = await this.dirOf(id);
    if (!d) return null;
    const audioDir = path.join(/*turbopackIgnore: true*/ d, "audio");
    const book = path.join(/*turbopackIgnore: true*/ audioDir, "takes.json");
    if (!(await exists(book))) return null;
    const parsed = takesSchema.safeParse(JSON.parse(await readFile(book, "utf8")));
    const take = parsed.success
      ? parsed.data.slices.find((s) => s.id === slice)?.takes.find((t) => t.n === n)
      : undefined;
    if (!take) return null;
    // 重錄過的版本在題組資料夾 audio/takes/ 底下（wav）；第 1 版在錄音快取（npy）。兩處以外一律不讀
    if (take.file) {
      const f = path.join(/*turbopackIgnore: true*/ audioDir, take.file);
      if (
        !isInside(path.join(/*turbopackIgnore: true*/ audioDir, "takes"), f) ||
        !(await exists(f))
      )
        return null;
      return { bytes: new Uint8Array(await readFile(f)), contentType: "audio/wav" };
    }
    if (!CACHE_KEY.test(take.key)) return null;
    const cache = path.join(
      /*turbopackIgnore: true*/ this.generatorDir,
      "speech",
      "mixed",
      "slice_cache",
    );
    const f = path.join(/*turbopackIgnore: true*/ cache, `${take.key}.npy`);
    if (!(await exists(f))) return null;
    const samples = readNpyFloat32(new Uint8Array(await readFile(f)));
    return { bytes: wavFromFloat32(samples), contentType: "audio/wav" };
  }
}
