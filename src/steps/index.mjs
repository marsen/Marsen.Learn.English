// 步驟清單：流程的順序只在這裡定義。
// 要新增步驟，建一個檔案（程式步驟）或一個資料夾（AI 步驟：prompt.md ＋ index.mjs），在這裡加一行。
// 每個步驟都有：name（名稱）、kind（program 程式／ai AI／human 人／provider 提供者）、
// needs（需要哪些檔案）、produces（產出哪些檔案）。
import draw from "./draw.mjs";
import plan from "./plan/index.mjs";
import paper from "./paper.mjs";
import script from "./script/index.mjs";
import validate from "./validate.mjs";
import blind from "./blind/index.mjs";
import blindCompare from "./blind-compare.mjs";
import review from "./review.mjs";
import speak from "./speak.mjs";
import bundle from "./bundle.mjs";

export const steps = [draw, plan, paper, script, validate, blind, blindCompare, review, speak, bundle];

// AI 步驟（用 prompt 種類 plan | script | blind 找）
export const aiSteps = Object.fromEntries(steps.filter((s) => s.kind === "ai").map((s) => [s.name, s]));
export const stepByName = (name) => steps.find((s) => s.name === name);
