import { describe, expect, it } from "vitest";
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { FolderSetExporter } from "./folderSetExporter";
import { QgCliWorkspace } from "./qgCliWorkspace";

describe("匯出到本機資料夾（#328）", () => {
  const root = mkdtempSync(path.join(tmpdir(), "export328-"));
  const results = path.join(root, "results");
  const target = path.join(root, "Downloads");
  mkdirSync(path.join(results, "sets", "s1-x-0001"), { recursive: true });
  mkdirSync(path.join(results, "sets", "s1-y-0001"), { recursive: true });
  mkdirSync(path.join(results, "exams", "12345678"), { recursive: true });
  for (const dir of [
    path.join("out", "s1-x-0001"),
    path.join("out", "exams", "12345678"),
  ]) {
    mkdirSync(path.join(results, dir), { recursive: true });
    writeFileSync(path.join(results, dir, "set.json"), `{"from":"${dir}"}`);
    writeFileSync(path.join(results, dir, "audio.mp3"), "mp3");
  }
  // 只有 set.json、沒有 audio.mp3
  mkdirSync(path.join(results, "out", "s1-y-0001"), { recursive: true });
  writeFileSync(path.join(results, "out", "s1-y-0001", "set.json"), "{}");
  mkdirSync(target);
  const ws = new QgCliWorkspace(results, path.join(root, "generator"));

  it("題組的成品在 out/<編號>/，完整考卷在 out/exams/<編號>/；不齊、不在出題資料夾的是 null", async () => {
    expect(await ws.bundleFiles("s1-x-0001")).toEqual([
      path.join(results, "out", "s1-x-0001", "set.json"),
      path.join(results, "out", "s1-x-0001", "audio.mp3"),
    ]);
    expect(await ws.bundleFiles("12345678")).toEqual([
      path.join(results, "out", "exams", "12345678", "set.json"),
      path.join(results, "out", "exams", "12345678", "audio.mp3"),
    ]);
    expect(await ws.bundleFiles("s1-y-0001")).toBeNull();
    expect(await ws.bundleFiles("s1-none-0001")).toBeNull();
  });

  it("在目的資料夾開新資料夾，一套一個子資料夾；同名資料夾已經在就失敗，不蓋掉", async () => {
    const ex = new FolderSetExporter(target, "linux");
    expect(await ex.isReady()).toBe(true);
    const folder = await ex.makeFolder("qg-upload-20261211-153045");
    expect(folder).toBe(path.join(target, "qg-upload-20261211-153045"));
    await ex.copy((await ws.bundleFiles("12345678")) ?? [], folder, "12345678");
    expect(readFileSync(path.join(folder, "12345678", "set.json"), "utf8")).toBe(
      `{"from":"${path.join("out", "exams", "12345678")}"}`,
    );
    expect(readFileSync(path.join(folder, "12345678", "audio.mp3"), "utf8")).toBe("mp3");
    await expect(ex.makeFolder("qg-upload-20261211-153045")).rejects.toThrow();
  });

  it("目的資料夾不存在：還沒準備好（不自己建）", async () => {
    expect(await new FolderSetExporter(path.join(root, "nope"), "linux").isReady()).toBe(
      false,
    );
  });

  it("不是 macOS 不開 Finder", async () => {
    expect(await new FolderSetExporter(target, "linux").reveal(target)).toBe(false);
  });
});
