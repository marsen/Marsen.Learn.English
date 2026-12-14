import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";
import boundaries from "eslint-plugin-boundaries";

/**
 * 分層規則（依賴方向）：app → presentation → application → domain ← infrastructure
 * 寫錯方向的 import 會直接讓 lint 失敗，架構不靠人記。
 */
const layers = {
  plugins: { boundaries },
  settings: {
    "import/resolver": { typescript: { alwaysTryTypes: true } },
    "boundaries/include": ["src/**/*"],
    // 測試檔可以跨層組裝（例如 application 測試用記憶體 repository）；proxy.ts、instrumentation.ts 是 Next.js 規定的位置
    "boundaries/ignore": [
      "src/**/*.test.ts",
      "src/**/*.test.tsx",
      "src/proxy.ts",
      "src/instrumentation.ts",
    ],
    "boundaries/elements": [
      { type: "domain", pattern: "src/domain/**", partialMatch: false },
      { type: "application", pattern: "src/application/**", partialMatch: false },
      { type: "infrastructure", pattern: "src/infrastructure/**", partialMatch: false },
      { type: "presentation", pattern: "src/presentation/**", partialMatch: false },
      { type: "app", pattern: "src/app/**", partialMatch: false },
    ],
  },
  rules: {
    "boundaries/no-unknown-files": 2,
    "boundaries/dependencies": [
      2,
      {
        default: "disallow",
        policies: [
          // domain：只能用 domain 自己（外部套件另由下方 domainPure 擋）
          {
            from: { element: { type: "domain" } },
            allow: { to: { element: { type: "domain" } } },
          },
          // application：domain + application
          {
            from: { element: { type: "application" } },
            allow: { to: { element: { types: { anyOf: ["domain", "application"] } } } },
          },
          // infrastructure：實作 domain/application 定義的 port
          {
            from: { element: { type: "infrastructure" } },
            allow: {
              to: {
                element: {
                  types: { anyOf: ["domain", "application", "infrastructure"] },
                },
              },
            },
          },
          // presentation：畫面元件，可用 application 的結果型別與 domain 的型別
          {
            from: { element: { type: "presentation" } },
            allow: {
              to: {
                element: { types: { anyOf: ["domain", "application", "presentation"] } },
              },
            },
          },
          // app：路由與 Server Action，負責把各層組起來
          {
            from: { element: { type: "app" } },
            allow: {
              to: {
                element: {
                  types: {
                    anyOf: [
                      "domain",
                      "application",
                      "infrastructure",
                      "presentation",
                      "app",
                    ],
                  },
                },
              },
            },
          },
        ],
      },
    ],
  },
};

// domain 必須是純 TypeScript：不能 import 任何外部套件（next、react、drizzle、zod…）
const domainPure = {
  files: ["src/domain/**/*.ts"],
  ignores: ["src/domain/**/*.test.ts"],
  rules: {
    "no-restricted-imports": [
      2,
      {
        patterns: [
          {
            regex: "^(?!@/domain/|\\./|\\.\\./).*",
            message: "domain 只能 import domain 自己的檔案，不能用外部套件或其他層",
          },
        ],
      },
    ],
  },
};

/**
 * 環境變數集中在 src/infrastructure/config/env.ts（Zod fail-fast），其他地方不直接讀 process.env。
 * 例外：instrumentation.ts 讀的 NEXT_RUNTIME 是 Next.js 自己設的執行環境，不是網站設定。
 */
const envOnlyInConfig = {
  files: ["src/**/*.{ts,tsx}"],
  ignores: [
    "src/**/*.test.{ts,tsx}",
    "src/infrastructure/config/env.ts",
    "src/instrumentation.ts",
  ],
  rules: {
    "no-restricted-properties": [
      2,
      {
        object: "process",
        property: "env",
        message:
          "環境變數只在 src/infrastructure/config/env.ts 讀，其他地方 import { env }",
      },
    ],
  },
};

/**
 * 網址帶語言（#360）：站內連結、伺服器端導向、revalidatePath 都要帶語言。
 * - next/link 不會補語言 → 用 LocaleLink／LocaleAnchor／ButtonLink（只有 LocaleLink.tsx 本身可以 import）
 * - <a href="/…"> 不會補語言 → 同上
 * - redirect／permanentRedirect 的網址要是 await localePath(…)
 * - revalidatePath 只會清一種語言 → 用 revalidateLocalized（只有 app/lib/revalidate.ts 本身可以呼叫）
 * 放在 domainPure 前面：domain 檔案的 no-restricted-imports 由 domainPure 覆蓋（它本來就擋所有外部套件）。
 */
const LOCALE_SYNTAX = [
  {
    selector:
      "CallExpression[callee.name=/^(redirect|permanentRedirect)$/]:not([arguments.0.type='AwaitExpression'][arguments.0.argument.callee.name='localePath'])",
    message: '伺服器端導向要帶語言：redirect(await localePath("/exam"))',
  },
  {
    selector:
      "JSXOpeningElement[name.name='a'] > JSXAttribute[name.name='href']:matches([value.value=/^\\//], [value.expression.value=/^\\//], [value.expression.quasis.0.value.raw=/^\\//])",
    message: '站內連結用 LocaleLink／LocaleAnchor／ButtonLink，<a href="/…"> 不會補語言',
  },
];
const localeLinks = {
  files: ["src/**/*.{ts,tsx}"],
  ignores: ["src/**/*.test.{ts,tsx}"],
  rules: {
    "no-restricted-imports": [
      2,
      {
        paths: [
          {
            name: "next/link",
            message:
              "站內連結用 LocaleLink／LocaleAnchor／ButtonLink（會補語言），不要直接用 next/link",
          },
        ],
      },
    ],
    "no-restricted-syntax": [
      2,
      ...LOCALE_SYNTAX,
      {
        selector: "CallExpression[callee.name='revalidatePath']",
        message:
          "revalidatePath 只會清一種語言，改用 revalidateLocalized（app/lib/revalidate.ts）",
      },
    ],
  },
};
// 兩個本身就是包裝的檔案：LocaleLink 包 next/link、revalidateLocalized 包 revalidatePath
const localeWrappers = [
  {
    files: ["src/presentation/components/LocaleLink.tsx"],
    rules: { "no-restricted-imports": 0 },
  },
  {
    files: ["src/app/lib/revalidate.ts"],
    rules: { "no-restricted-syntax": [2, ...LOCALE_SYNTAX] },
  },
];

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  layers,
  envOnlyInConfig,
  localeLinks,
  ...localeWrappers,
  domainPure,
  // App Router 專案沒有 pages/，關掉只適用 pages/ 的規則
  { rules: { "@next/next/no-html-link-for-pages": "off" } },
  prettier,
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "drizzle/**",
    "generator/**",
  ]),
]);
