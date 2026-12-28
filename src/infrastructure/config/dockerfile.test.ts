import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import nextConfig from "../../../next.config";

/**
 * Next.js output: "standalone" 不會自動複製 public/ 和 .next/static/，
 * 沒複製的話正式環境 /landing-demo/audio.mp3 等靜態檔會回 404。
 */
const dockerfile = readFileSync("Dockerfile", "utf8");
const runStage = dockerfile.replace(/^\s*#.*\n/gm, "").split(/^FROM .* AS run\b.*\n/m)[1];
const dockerignore = readFileSync(".dockerignore", "utf8")
  .replace(/^\s*#.*\n/gm, "")
  .split(/\r?\n/)
  .map((line) => line.trim());

describe("Dockerfile standalone 靜態檔", () => {
  it("run 階段應該複製 .next/static 和 public", () => {
    if (nextConfig.output !== "standalone") return;
    expect(runStage).toBeDefined();
    expect(runStage).toMatch(
      /^COPY --from=build \/app\/\.next\/static \.\/\.next\/static\s*$/m,
    );
    expect(runStage).toMatch(/^COPY --from=build \/app\/public \.\/public\s*$/m);
  });

  it(".dockerignore 不應該排除 public", () => {
    expect(dockerignore).not.toContain("public");
    expect(dockerignore).not.toContain("/public");
    expect(dockerignore).not.toContain("public/");
  });
});
