// 路人主線實跑（#378）：把 dev 資料庫砍光重建，放進一份公開考卷。
// 只由 scripts/e2e-guest.mjs 在防呆（resetGuard.mjs）放行後呼叫；連線字串由呼叫端明確傳進來。
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { copyFile, mkdir, readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { neon } from "@neondatabase/serverless";

/** seed 的公開考卷（spec 也用這個編號） */
export const SEED_SET_ID = "s1-sample-0001";
const SET_JSON = "tests/fixtures/set.sample.json";
const AUDIO = "public/landing-demo/audio.mp3";
// 跟 src/domain/examSet/bundle.ts 的 TIMING_FIELDS 一樣：時間軸只留播放需要的欄位
const TIMING_FIELDS = ["type", "id", "start", "end", "questions", "seconds", "group"];

/** 在子程序跑專案的指令，連線字串明確帶入（drizzle.config.ts 的 dotenv 不會覆蓋已經有的變數） */
function run(root, cmd, args, databaseUrl) {
  const r = spawnSync(cmd, args, {
    cwd: root,
    stdio: "inherit",
    env: { ...process.env, DATABASE_URL: databaseUrl },
  });
  if (r.status !== 0)
    throw new Error(`${cmd} ${args.join(" ")} 失敗（結束碼 ${r.status}）`);
}

/**
 * @param {{ root: string; databaseUrl: string; audioDir: string }} opts
 */
export async function resetDatabase({ root, databaseUrl, audioDir }) {
  const sql = neon(databaseUrl);

  console.log("[e2e] 清空資料庫（drop schema）…");
  await sql`DROP SCHEMA IF EXISTS drizzle CASCADE`;
  await sql`DROP SCHEMA IF EXISTS public CASCADE`;
  await sql`CREATE SCHEMA public`;

  console.log("[e2e] 跑 migration…");
  run(root, resolve(root, "node_modules/.bin/drizzle-kit"), ["migrate"], databaseUrl);

  console.log("[e2e] seed 管理員帳號…");
  run(root, process.execPath, [resolve(root, "scripts/db-seed.mjs")], databaseUrl);

  console.log("[e2e] seed 公開考卷…");
  const b = JSON.parse(await readFile(resolve(root, SET_JSON), "utf8"));
  const audioPath = resolve(root, AUDIO);
  const sha = createHash("sha256")
    .update(await readFile(audioPath))
    .digest("hex");
  const audioKey = `${b.set_id}/audio-${sha.slice(0, 8)}.mp3`;
  const target = resolve(root, audioDir, audioKey);
  await mkdir(dirname(target), { recursive: true });
  await copyFile(audioPath, target);

  const timing = {
    totalSeconds: b.timing.total_seconds,
    events: b.timing.events.map((e) =>
      Object.fromEntries(
        TIMING_FIELDS.filter((k) => e[k] !== undefined).map((k) => [k, e[k]]),
      ),
    ),
  };
  const aiVerdict =
    b.provenance?.ai_review?.verdict === "needs_human" ? "needs_human" : "pass";
  const [{ id: adminId }] =
    await sql`SELECT id FROM accounts WHERE email = 'admin@marsen.me'`;

  await sql.transaction([
    sql`INSERT INTO exam_sets
          (set_id, title, topic, question_count, paper, timing, audio_key, ai_verdict,
           schema_minor, status, access, uploaded_by, uploaded_at)
        VALUES
          (${b.set_id}, ${b.title}, ${b.topic}, ${b.question_count},
           ${JSON.stringify(b.paper)}::jsonb, ${JSON.stringify(timing)}::jsonb, ${audioKey},
           ${aiVerdict}, 0, 'approved', 'public', ${adminId}, now())`,
    sql`INSERT INTO exam_set_privates (set_id, answers, provenance, transcript)
        VALUES (${b.set_id}, ${JSON.stringify(b.answers)}::jsonb,
                ${JSON.stringify(b.provenance)}::jsonb, NULL)`,
  ]);
  console.log(`[e2e] ✓ ${b.set_id}（公開、合格，錄音 ${audioKey}）`);
}
