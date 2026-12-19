// scripts/db-seed.mts（TypeScript）用的型別；實作在 envFiles.mjs
export const LOCAL_FILE: string;
export const E2E_FILE: string;
export function mainCheckoutDir(root: string): string | null;
export function findFirst(
  name: string,
  dirs: (string | null)[],
  exists: (path: string) => boolean,
): string | null;
export function readEnvFiles(
  root: string,
  main?: string | null,
): {
  local: Record<string, string>;
  e2e: Record<string, string>;
  localPath: string | null;
  e2ePath: string | null;
};
export const NEXT_DEV_ENV_FILES: string[];
export function nextDevEnvLeaks(
  root: string,
  keys: string[],
): { file: string; keys: string[] }[];
