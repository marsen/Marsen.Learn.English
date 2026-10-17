// 載入出題用的內容與規則：主題庫（data/topics）、陷阱配方、考試設定。
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const readJson = (p) => JSON.parse(readFileSync(p, "utf8"));

export function loadContent() {
  const dir = join(root, "data/topics");
  return {
    topics: readdirSync(dir).filter((f) => f.endsWith(".json")).sort().map((f) => readJson(join(dir, f))),
    recipes: readJson(join(root, "data/recipes/section1.json")),
    profile: readJson(join(root, "config/exam-profile.json")),
  };
}
