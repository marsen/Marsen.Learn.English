import test from "node:test";
import assert from "node:assert/strict";
import { cpSync, mkdtempSync, mkdirSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { newMeta, stamp, saveMeta, readSet } from "../src/core/meta.mjs";
import { makeArtifactInfo } from "../src/core/artifact.mjs";
import { prepareBundle, writeBundle, readBundle } from "../src/steps/bundle.mjs";
import { runTextStep } from "../src/pipeline.mjs";
import { getTextProvider } from "../src/providers/text/index.mjs";
import { getSpeechProvider } from "../src/providers/speech/index.mjs";
import { createKokoroProvider } from "../src/providers/speech/kokoro.mjs";
import { content } from "./helpers.mjs";

const SRC = join(import.meta.dirname, "fixtures", "set-sample");

// 建一份「已審、有錄音」的題組；錄音是合成的假檔，時間軸依逐字稿產生
function voiced({ review = true } = {}) {
  const dir = mkdtempSync(join(tmpdir(), "bundle-"));
  cpSync(SRC, dir, { recursive: true });
  const set = readSet(dir);
  const meta = newMeta({ dir, skeleton: set.skeleton });
  meta.inputs = makeArtifactInfo({ topic: content.topics.find((t) => t.id === set.skeleton.topic), recipes: content.recipes, profile: content.profile }).inputs;
  for (const s of ["skeleton", "paper"]) stamp(meta, set, s);
  stamp(meta, set, "plan", { model: "m1", mode: "manual" }); stamp(meta, set, "script", { model: "m2", mode: "manual" });
  stamp(meta, set, "validate", { ok: true, block: 0, warn: 1 });
  stamp(meta, set, "blind", { model: "m3", mode: "manual", warnings: 0 });
  if (review) stamp(meta, set, "review", { by: "tester" });
  saveMeta(dir, meta, set);
  mkdirSync(join(dir, "audio"));
  writeFileSync(join(dir, "audio/full.mp3"), Buffer.alloc(20_000, 7));
  const events = set.script.turns.map((t, i) => ({ type: "turn", id: `t${i}`, start: i, end: i + 1, text: t.text, speaker: t.speaker }));
  writeFileSync(join(dir, "audio/timing.json"), JSON.stringify({ set_id: meta.set_id, total_seconds: events.length, events }));
  return dir;
}

test("bundle：審過的題組輸出 set.json + audio.mp3，且讀得回來", () => {
  const dir = voiced(); const out = mkdtempSync(join(tmpdir(), "out-"));
  const prep = prepareBundle({ dir, content });
  assert.ok(prep.ok, prep.problems.join(";"));
  const w = writeBundle({ prep, outDir: out });
  assert.ok(existsSync(w.setJson) && existsSync(w.audio));
  const { setJson } = readBundle(w.dir);
  assert.equal(setJson.schema_version, 1);
  assert.equal(setJson.audio.file, "audio.mp3");
  assert.equal(setJson.provenance.review.by, "tester");
  assert.equal(setJson.provenance.script.model, "m2");
  assert.equal(setJson.provenance.validate.warn, 1);
  assert.ok(setJson.timing.events.every((e) => !("text" in e) && !("speaker" in e)), "時間軸不帶逐字稿");
  assert.ok(!("turns" in setJson), "結構檔不含逐字稿");
  rmSync(dir, { recursive: true }); rmSync(out, { recursive: true });
});

test("bundle：沒審稿預設不給打包，明確允許才行", () => {
  const dir = voiced({ review: false });
  const a = prepareBundle({ dir, content });
  assert.equal(a.ok, false);
  assert.match(a.problems.join(), /審稿/);
  const b = prepareBundle({ dir, content, allowUnreviewed: true });
  assert.ok(b.ok); assert.equal(b.setJson.provenance.review, null); assert.ok(b.warnings.length);
  rmSync(dir, { recursive: true });
});

test("bundle：錄音與逐字稿對不上、缺錄音、錄音被動過都擋下", () => {
  const dir = voiced();
  const tp = join(dir, "audio/timing.json");
  const t = JSON.parse(readFileSync(tp, "utf8")); t.events[0].text += "!"; writeFileSync(tp, JSON.stringify(t));
  assert.match(prepareBundle({ dir, content }).problems.join(), /對不上/);
  rmSync(join(dir, "audio/full.mp3"));
  assert.match(prepareBundle({ dir, content }).problems.join(), /缺少 audio\/full\.mp3/);
  rmSync(dir, { recursive: true });

  const d2 = voiced(); const out = mkdtempSync(join(tmpdir(), "out-"));
  const w = writeBundle({ prep: prepareBundle({ dir: d2, content }), outDir: out });
  writeFileSync(w.audio, Buffer.alloc(20_000, 9));
  assert.throws(() => readBundle(w.dir), /不一致/);
  rmSync(d2, { recursive: true }); rmSync(out, { recursive: true });
});

test("文字提供者 manual：先寫出 prompt 回報 pending，放入回覆後組回題組", async () => {
  const dir = mkdtempSync(join(tmpdir(), "gen-"));
  cpSync(SRC, dir, { recursive: true });
  const provider = getTextProvider("manual");
  const first = await runTextStep({ provider, kind: "blind", dir, content });
  assert.equal(first.status, "pending");
  assert.ok(existsSync(join(dir, "prompts/blind.md")));
  mkdirSync(join(dir, "responses"));
  writeFileSync(join(dir, "responses/blind.json"), JSON.stringify({ answers: [] }));
  const second = await runTextStep({ provider, kind: "blind", dir, content, model: "x" });
  assert.equal(second.status, "done");
  assert.ok(JSON.parse(readFileSync(join(dir, "check.json"), "utf8")).answers);
  rmSync(dir, { recursive: true });
});

test("文字提供者可抽換：假提供者直接回資料", async () => {
  const dir = mkdtempSync(join(tmpdir(), "gen-"));
  cpSync(SRC, dir, { recursive: true });
  const seen = [];
  const fake = { name: "fake", async generate({ kind, prompt }) { seen.push([kind, prompt.length > 0]); return { status: "done", data: { answers: [] }, model: "fake-1" }; } };
  const out = await runTextStep({ provider: fake, kind: "blind", dir, content });
  assert.equal(out.provider, "fake"); assert.deepEqual(seen, [["blind", true]]);
  rmSync(dir, { recursive: true });
});

test("語音提供者 kokoro：以正確參數呼叫 Python，失敗時給可讀的錯誤", async () => {
  const calls = [];
  const spawn = (py, args, opt) => { calls.push({ py, args, cwd: opt.cwd }); return { status: 0, stdout: "ok", stderr: "" }; };
  const p = createKokoroProvider({ python: "py3", spawn });
  const r = await p.synthesize({ setDir: "/s/x", outDir: "/s/x/audio", pauseSeconds: 20, checkSeconds: 30, scenario: "a" });
  assert.equal(calls[0].py, "py3");
  assert.deepEqual(calls[0].args.slice(0, 7), ["make_audio.py", "/s/x", "/s/x/audio", "--pause", "20", "--check", "30"]);
  assert.ok(calls[0].args.includes("--no-asr") && calls[0].args.includes("--scenario"));
  assert.ok(calls[0].cwd.endsWith("speech/kokoro"));
  assert.equal(r.audioPath, "/s/x/audio/full.mp3");
  const bad = createKokoroProvider({ spawn: () => ({ status: 1, stdout: "", stderr: "boom" }) });
  await assert.rejects(bad.synthesize({ setDir: "/a", outDir: "/b" }), /Kokoro 合成失敗.*boom/);
  assert.throws(() => getSpeechProvider("nope"), /沒有這個語音提供者/);
});
