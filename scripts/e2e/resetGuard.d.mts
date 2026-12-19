// scripts/db-seed.mts（TypeScript）用的型別；實作在 resetGuard.mjs
export const DROPPED_KEYS: string[];
export const DEFAULT_AUDIO_DIR: string;
export function prepareE2eEnv(input: {
  shell: Record<string, string | undefined>;
  local: Record<string, string>;
  e2e: Record<string, string>;
}): Record<string, string>;
export function checkResetTarget(
  env: Record<string, string | undefined>,
): { ok: true; databaseUrl: string; audioDir: string } | { ok: false; reason: string };
