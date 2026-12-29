import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { matchesGlob } from "node:path";
import nextConfig from "../../../next.config";

/**
 * Next.js output: "standalone" 不會自動複製 public/ 和 .next/static/，
 * 沒複製的話正式環境 /landing-demo/audio.mp3 等靜態檔會回 404。
 */
const dockerfile = readFileSync("Dockerfile", "utf8");
const dockerignore = readFileSync(".dockerignore", "utf8");

/** 錄音檔和它的每一層上層目錄，任何一個被排除就進不了映像檔 */
const AUDIO_PATHS = ["public", "public/landing-demo", "public/landing-demo/audio.mp3"];

/** 不會讓檔案變少的 COPY 選項（--exclude 會漏檔，所以不准） */
const HARMLESS_OPTION = /^--(chown=.+|chmod=.+|link)$/;

/** run 階段（到下一個 FROM 為止）有沒有從 build 階段把 source 完整複製到 target */
function runStageCopies(content: string, source: string, target: string): boolean {
  const runStage = content
    .replace(/^\s*#.*\n/gm, "")
    .split(/^(?=FROM\s)/m)
    .find((stage) => /^FROM .* AS run\s*\n/.test(stage));
  return (runStage ?? "").split("\n").some((line) => {
    const [instruction, ...args] = line.trim().split(/\s+/);
    const options = args.filter((arg) => arg.startsWith("--"));
    const paths = args.filter((arg) => !arg.startsWith("--"));
    return (
      instruction === "COPY" &&
      options.includes("--from=build") &&
      options.every((o) => o === "--from=build" || HARMLESS_OPTION.test(o)) &&
      paths.join(" ") === `${source} ${target}`
    );
  });
}

/**
 * 會把錄音檔排除的規則。故意比 Docker 嚴：
 * 沒有 / 的規則（如 *.mp3）Docker 只比根目錄，這裡每一層都比；! 開頭的加回規則不處理。
 */
function rulesExcludingAudio(content: string): string[] {
  return content
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line && !/^[#!]/.test(line))
    .filter((line) => {
      const rule = line.replace(/^(\.?\/)+/, "").replace(/\/+$/, "");
      const globs = rule.includes("/") ? [rule] : [rule, `**/${rule}`];
      return AUDIO_PATHS.some((path) => globs.some((glob) => matchesGlob(path, glob)));
    });
}

describe("Dockerfile standalone 靜態檔", () => {
  it("run 階段應該複製 .next/static 和 public", () => {
    if (nextConfig.output !== "standalone") return;
    expect(runStageCopies(dockerfile, "/app/.next/static", "./.next/static")).toBe(true);
    expect(runStageCopies(dockerfile, "/app/public", "./public")).toBe(true);
  });

  describe.each([
    ["/app/public", "./public"],
    ["/app/.next/static", "./.next/static"],
  ])("改動 %s 的 COPY", (source, target) => {
    const copyLine = `COPY --from=build ${source} ${target}\n`;
    const copiesAfter = (replacement: string, appended = "") => {
      const changed = dockerfile.replace(copyLine, replacement);
      expect(changed).not.toBe(dockerfile);
      return runStageCopies(changed + appended, source, target);
    };

    it.each([
      ["整行拿掉", ""],
      ["註解掉", `# ${copyLine}`],
      ["從別的階段複製", `COPY --from=deps ${source} ${target}\n`],
      ["沒寫 --from", `COPY ${source} ${target}\n`],
      ["用 --exclude 漏檔", `COPY --from=build --exclude=*.mp3 ${source} ${target}\n`],
      ["來源錯", `COPY --from=build ${source}2 ${target}\n`],
      ["目的地錯", `COPY --from=build ${source} ${target}2\n`],
    ])("應該判沒複製：%s", (_, replacement) => {
      expect(copiesAfter(replacement)).toBe(false);
    });

    it("應該判沒複製：移到 run 後面的階段", () => {
      expect(copiesAfter("", `\nFROM base AS extra\n${copyLine}`)).toBe(false);
    });

    it("應該判有複製：run 後面只是多一個階段", () => {
      const changed = `${dockerfile}\nFROM base AS extra\nRUN true\n`;
      expect(runStageCopies(changed, source, target)).toBe(true);
    });

    it.each([
      ["前", `COPY --chown=node:node --from=build ${source} ${target}\n`],
      ["後", `COPY --from=build --chown=node:node ${source} ${target}\n`],
    ])("應該判有複製：--chown 放在 --from %s面", (_, replacement) => {
      expect(copiesAfter(replacement)).toBe(true);
    });
  });
});

describe(".dockerignore", () => {
  it("不應該排除 public 的檔案", () => {
    expect(rulesExcludingAudio(dockerignore)).toEqual([]);
  });

  it.each([
    "public",
    "/public",
    "public/",
    "public/**",
    "public/*",
    "**/public",
    "*.mp3",
    "**/*.mp3",
    "public/landing-demo",
  ])("應該判排除：%s", (rule) => {
    expect(rulesExcludingAudio(rule)).toEqual([rule]);
  });

  it.each(["# public", "public2", "docs/public", "*.png"])("應該放行：%s", (rule) => {
    expect(rulesExcludingAudio(rule)).toEqual([]);
  });
});
