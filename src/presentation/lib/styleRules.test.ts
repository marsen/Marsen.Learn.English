import { describe, it, expect } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";

/**
 * 畫面樣式規則（#365，原本寫在 CLAUDE.md）：
 * 1. 顏色只用 globals.css 的 token（primary、muted…），不寫死顏色
 * 2. 共用元件（presentation/components/ui/）的 className 只放排版，顏色、字級、字型用元件參數（variant、size）
 *    原因：同一種屬性有兩個 Tailwind class 時，生效的是 CSS 裡排後面的，不是 className 裡寫後面的
 */

function filesUnder(dir: string, ext: RegExp): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return filesUnder(path, ext);
    return ext.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

/** 拿掉註解（註解裡的 #360 這種 issue 編號不算顏色）；`://` 是網址不是註解 */
const withoutComments = (src: string) =>
  src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

/** globals.css 的顏色 token（@theme 的 --color-*） */
const TOKENS = [
  ...readFileSync("src/app/globals.css", "utf8").matchAll(/--color-([a-z0-9-]+)\s*:/g),
].map((m) => m[1]);

const PALETTE =
  "red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|slate|gray|zinc|neutral|stone";
const HARD_CODED = new RegExp(
  [
    "#[0-9a-fA-F]{3,8}\\b", // #fff、#d97706
    "\\b(rgba?|hsla?|oklch|oklab|hwb|lab|lch)\\(", // rgb(…)、oklch(…)
    `\\b[a-z]+(-[a-z]+)?-(${PALETTE})-\\d{2,3}\\b`, // bg-yellow-100、text-red-600
    "\\b(bg|text|border|ring|fill|stroke|from|via|to|outline|decoration|divide|shadow)-(white|black)\\b",
  ].join("|"),
);

/**
 * 寫死顏色的例外（檔名 → 原因）
 */
const HARD_CODED_ALLOWED: Record<string, string> = {
  // token 本身定義在這裡
  "src/app/globals.css": "顏色 token 的定義",
  // 信件在收件人的信箱裡顯示，讀不到網站的 CSS 變數，只能寫死
  "src/infrastructure/mail/loginCodeMail.ts": "登入信的 HTML，信箱不支援網站的 CSS 變數",
  // Google 的商標，品牌規範不准改顏色，也不該跟著網站色系換
  "src/presentation/components/GoogleLogo.tsx": "Google 商標的四個品牌色",
};

describe("畫面樣式規則", () => {
  it("應該不寫死顏色（只用 globals.css 的 token）", () => {
    const bad = filesUnder("src", /\.(tsx?|css)$/)
      .filter((path) => !(path in HARD_CODED_ALLOWED))
      .flatMap((path) =>
        withoutComments(readFileSync(path, "utf8"))
          .split("\n")
          .flatMap((line, i) => {
            const m = line.match(HARD_CODED);
            return m ? [`${path}:${i + 1} ${m[0]}`] : [];
          }),
      );
    expect(bad).toEqual([]);
  });

  it("應該能認出寫死的顏色（檢查本身沒壞）", () => {
    expect(HARD_CODED.test(`className="bg-yellow-100"`)).toBe(true);
    expect(HARD_CODED.test(`color: #d97706;`)).toBe(true);
    expect(HARD_CODED.test(`className="text-white"`)).toBe(true);
    expect(HARD_CODED.test(`className="bg-primary text-muted-foreground"`)).toBe(false);
  });
});

/** 共用元件：ui/ 底下 export 的元件與 buttonClass */
const UI_DIR = "src/presentation/components/ui";
const UI_NAMES = new Set(
  filesUnder(UI_DIR, /\.tsx$/).flatMap((path) =>
    [...readFileSync(path, "utf8").matchAll(/export function ([A-Za-z]\w*)/g)].map(
      (m) => m[1],
    ),
  ),
);

const COLOR_PREFIX =
  "text|bg|border(-[trblxyse])?|ring|ring-offset|outline|fill|stroke|decoration|divide|shadow|from|via|to|accent|caret|placeholder";
const COLOR_VALUE = [
  ...TOKENS,
  "white",
  "black",
  "transparent",
  "current",
  "inherit",
  `(${PALETTE})-\\d{2,3}`,
  "\\[[^\\]]+\\]", // 任意值 bg-[#fff]、text-[var(--x)]
].join("|");
/** 不是排版的 class：顏色、字級、字型 */
const NOT_LAYOUT = new RegExp(
  [
    `^(${COLOR_PREFIX})-(${COLOR_VALUE})(\\/\\d+)?$`,
    "^text-(xs|sm|base|lg|\\d?xl)$",
    "^font-",
    "^leading-",
    "^tracking-",
  ].join("|"),
);

/** 一個 class 去掉 md:、hover: 等前綴與 ! */
const bare = (cls: string) => cls.slice(cls.lastIndexOf(":") + 1).replace(/^!|!$/g, "");

/** 從 className 的值（字串、樣板字串、三元運算…）收集寫死的 class 文字 */
function literalTexts(node: ts.Node): string[] {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node))
    return [node.text];
  if (ts.isTemplateExpression(node))
    return [
      node.head.text,
      ...node.templateSpans.flatMap((s) => [
        ...literalTexts(s.expression),
        s.literal.text,
      ]),
    ];
  const out: string[] = [];
  node.forEachChild((c) => {
    out.push(...literalTexts(c));
  });
  return out;
}

/** 檔案裡用共用元件時帶的 className 中，不是排版的 class */
function nonLayoutClasses(path: string): string[] {
  const src = ts.createSourceFile(
    path,
    readFileSync(path, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const found: string[] = [];
  const check = (value: ts.Node) => {
    for (const cls of literalTexts(value).join(" ").split(/\s+/).filter(Boolean)) {
      if (NOT_LAYOUT.test(bare(cls))) {
        const { line } = src.getLineAndCharacterOfPosition(value.getStart());
        found.push(`${path}:${line + 1} ${cls}`);
      }
    }
  };
  const visit = (node: ts.Node) => {
    // <Button className="…">
    if (
      (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) &&
      UI_NAMES.has(node.tagName.getText(src))
    ) {
      for (const attr of node.attributes.properties) {
        if (
          ts.isJsxAttribute(attr) &&
          attr.name.getText(src) === "className" &&
          attr.initializer
        )
          check(attr.initializer);
      }
    }
    // buttonClass({ className: "…" })
    if (
      ts.isCallExpression(node) &&
      UI_NAMES.has(node.expression.getText(src)) &&
      node.arguments[0] &&
      ts.isObjectLiteralExpression(node.arguments[0])
    ) {
      for (const prop of node.arguments[0].properties) {
        if (ts.isPropertyAssignment(prop) && prop.name.getText(src) === "className")
          check(prop.initializer);
      }
    }
    node.forEachChild(visit);
  };
  visit(src);
  return found;
}

describe("共用元件的 className 只放排版", () => {
  it("應該找得到共用元件（檢查本身沒壞）", () => {
    expect(UI_NAMES.has("Button")).toBe(true);
    expect(UI_NAMES.has("buttonClass")).toBe(true);
    expect(TOKENS).toContain("primary");
  });

  it("應該不在共用元件的 className 放顏色、字級、字型（改用 variant、size）", () => {
    const bad = filesUnder("src", /\.tsx?$/).flatMap(nonLayoutClasses);
    expect(bad).toEqual([]);
  });

  it("應該分得出排版和顏色、字級（檢查本身沒壞）", () => {
    for (const cls of [
      "mt-4",
      "w-full",
      "md:justify-end",
      "border-b",
      "text-left",
      "shadow-lg",
    ])
      expect(NOT_LAYOUT.test(bare(cls)), cls).toBe(false);
    for (const cls of [
      "text-sm",
      "md:text-lg",
      "bg-primary",
      "hover:text-muted-foreground",
      "font-semibold",
      "border-red-500",
      "text-[#fff]",
    ])
      expect(NOT_LAYOUT.test(bare(cls)), cls).toBe(true);
  });
});
