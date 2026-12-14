import { spawn } from "node:child_process";
import { readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { z } from "zod";
import type {
  CommandOutcome,
  QgWorkspace,
  StudioCommand,
  TakeAudio,
} from "@/application/studio/ports";
import { examSliceOf, isStudioId } from "@/domain/studio/slice";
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
        kind: z.string().nullish(),
        takes: z.array(
          z
            .object({ n: z.number(), key: z.string(), file: z.string().nullish() })
            .loose(),
        ),
      })
      .loose(),
  ),
});

const examSchema = z.object({
  sections: z.array(z.object({ section: z.number().int(), set_dir: z.string() }).loose()),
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
 * 讀的資料用 `studio`（只讀）；會改資料夾的都是出題工具原本的指令（retake、pick、bundle、listen、audition、revoice --role）。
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
    if (c.kind === "audition" || c.kind === "revoice") {
      // #327：完整考卷換的是那一段的題組（和重錄一樣）
      const set = this.isExam(d)
        ? (await this.examSections(d)).find((x) => x.section === c.section)?.dir
        : c.section === null
          ? d
          : undefined;
      if (!set) return { ok: false, output: `找不到第 ${c.section} 段` };
      const r = await this.exec(
        c.kind === "audition"
          ? ["audition", set, c.role, c.voice]
          : ["revoice", set, "--role", c.role, "--to", c.voice],
      );
      return { ok: r.code === 0, output: [r.stdout, r.stderr].join("\n").trim() };
    }
    if (this.isExam(d)) {
      // 完整考卷：重錄、換版本只改那一段題組（不重組，Marsen 2026-12-06：換好再一次打包）；打包＝用 exam 照原編號重組
      const sections = await this.examSections(d);
      if (c.kind === "bundle") {
        const r = await this.exec(["exam", ...sections.map((x) => x.dir), "--id", c.id]);
        return { ok: r.code === 0, output: [r.stdout, r.stderr].join("\n").trim() };
      }
      if (c.kind === "retake" || c.kind === "pick") {
        const hit = examSliceOf(c.slice);
        const set = hit && sections.find((x) => x.section === hit.section);
        if (!hit || !set) return { ok: false, output: `找不到片段 ${c.slice}` };
        const r = await this.exec(
          c.kind === "retake"
            ? ["retake", set.dir, hit.slice]
            : ["pick", set.dir, hit.slice, String(c.take)],
        );
        return { ok: r.code === 0, output: [r.stdout, r.stderr].join("\n").trim() };
      }
    }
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

  async examsUsing(setId: string): Promise<string[]> {
    const examsDir = path.join(/*turbopackIgnore: true*/ this.location, "exams");
    const entries = await readdir(examsDir, { withFileTypes: true }).catch(() => []);
    const hits: string[] = [];
    for (const e of entries) {
      if (!e.isDirectory() || !isStudioId(e.name)) continue;
      const d = path.join(/*turbopackIgnore: true*/ examsDir, e.name);
      const sections = await this.examSections(d).catch(() => []);
      if (sections.some((x) => path.basename(x.dir) === setId)) hits.push(e.name);
    }
    return hits.sort();
  }

  private isExam(d: string): boolean {
    return path.basename(path.dirname(d)) === "exams";
  }

  /** 完整考卷用到的題組：只認出題資料夾 sets/ 底下同名的（exam.json 記的是絕對路徑，可能是別台電腦的），照段序 */
  private async examSections(d: string): Promise<{ section: number; dir: string }[]> {
    const parsed = examSchema.safeParse(
      JSON.parse(
        await readFile(path.join(/*turbopackIgnore: true*/ d, "exam.json"), "utf8"),
      ),
    );
    if (!parsed.success) return [];
    const sets = path.join(/*turbopackIgnore: true*/ this.location, "sets");
    return parsed.data.sections
      .map((x) => ({
        section: x.section,
        dir: path.join(/*turbopackIgnore: true*/ sets, path.basename(x.set_dir)),
      }))
      .filter((x) => isInside(sets, x.dir))
      .sort((a, b) => a.section - b.section);
  }

  async setAudio(id: string): Promise<Uint8Array | null> {
    const d = await this.dirOf(id);
    if (!d) return null;
    const f = path.join(/*turbopackIgnore: true*/ d, "audio", "full.mp3");
    return (await exists(f)) ? new Uint8Array(await readFile(f)) : null;
  }

  async auditionAudio(id: string, voice: string): Promise<TakeAudio | null> {
    let d = await this.dirOf(id);
    if (!d) return null;
    if (this.isExam(d)) {
      const hit = examSliceOf(voice);
      const set =
        hit && (await this.examSections(d)).find((x) => x.section === hit.section);
      if (!hit || !set) return null;
      d = set.dir;
      voice = hit.slice;
    }
    // 只讀 audio/auditions/ 底下（#327，generator/src/role_voice.py 寫的 <聲音>.npy）
    const dir = path.join(/*turbopackIgnore: true*/ d, "audio", "auditions");
    const f = path.join(/*turbopackIgnore: true*/ dir, `${voice}.npy`);
    if (!isStudioId(voice) || !isInside(dir, f) || !(await exists(f))) return null;
    return npyAsWav(f);
  }

  async takeAudio(id: string, slice: string, n: number): Promise<TakeAudio | null> {
    let d = await this.dirOf(id);
    if (!d) return null;
    if (this.isExam(d)) {
      const hit = examSliceOf(slice);
      const set =
        hit && (await this.examSections(d)).find((x) => x.section === hit.section);
      if (!hit || !set || !(await exists(set.dir))) return null;
      d = set.dir;
      slice = hit.slice;
    }
    const audioDir = path.join(/*turbopackIgnore: true*/ d, "audio");
    const book = path.join(/*turbopackIgnore: true*/ audioDir, "takes.json");
    if (!(await exists(book))) return null;
    const parsed = takesSchema.safeParse(JSON.parse(await readFile(book, "utf8")));
    const sl = parsed.success
      ? parsed.data.slices.find((s) => s.id === slice)
      : undefined;
    const take = sl?.takes.find((t) => t.n === n);
    if (!sl || !take) return null;
    // 找法和出題工具一樣（generator/src/takes.py 的 take_file，#330）：
    // 題組資料夾 audio/takes/ 底下的 .npy → 搬移前的版本看舊共用池 slice_cache（旁白另看共用的 announce_cache）→ 題組資料夾的 wav。
    // 這幾處以外一律不讀
    const f = take.file ? path.join(/*turbopackIgnore: true*/ audioDir, take.file) : null;
    if (f && !isInside(path.join(/*turbopackIgnore: true*/ audioDir, "takes"), f))
      return null;
    if (f && f.endsWith(".npy")) return (await exists(f)) ? npyAsWav(f) : null;
    if ((!f || take.n === 1) && CACHE_KEY.test(take.key)) {
      const mixed = path.join(
        /*turbopackIgnore: true*/ this.generatorDir,
        "speech",
        "mixed",
      );
      const pools =
        sl.kind === "announce" ? ["announce_cache", "slice_cache"] : ["slice_cache"];
      for (const pool of pools) {
        const c = path.join(/*turbopackIgnore: true*/ mixed, pool, `${take.key}.npy`);
        if (await exists(c)) return npyAsWav(c);
      }
    }
    if (!f || !(await exists(f))) return null;
    return { bytes: new Uint8Array(await readFile(f)), contentType: "audio/wav" };
  }
}

async function npyAsWav(f: string): Promise<TakeAudio> {
  const samples = readNpyFloat32(new Uint8Array(await readFile(f)));
  return { bytes: wavFromFloat32(samples), contentType: "audio/wav" };
}
