"use client";

import { useEffect, useMemo, useRef, useState, useTransition } from "react";
import { useTranslations } from "next-intl";
import type { StudioCommand } from "@/application/studio/ports";
import type { CommandResult } from "@/application/studio/studio";
import type { StudioSetView as View } from "@/application/studio/studioView";
import { issuesOf } from "@/domain/studio/issues";
import { retakeBlock, sliceAt } from "@/domain/studio/slice";
import { roleKey } from "@/domain/studio/roleVoice";
import { ReviewForm, type MainPlayer } from "@/presentation/components/admin/ReviewForm";
import { NarratorVoices } from "@/presentation/components/admin/review/NarratorVoices";
import { Alert } from "@/presentation/components/ui/Alert";
import { Button } from "@/presentation/components/ui/Button";
import { IssueText, SliceEditor, type PlayingTake } from "./SliceEditor";
import { RoleVoices } from "./RoleVoices";

type Props = {
  view: View;
  /** 整段錄音的網址（帶錄音指紋，換了錄音網址就變） */
  audioUrl: string;
  /** 片段錄音網址的開頭：<takeUrlBase>/<片段>/<第幾版> */
  takeUrlBase: string;
  /** 試聽錄音網址的開頭：<auditionUrlBase>/<聲音>（#327） */
  auditionUrlBase: string;
  /** 錄音的指紋：重錄、選版之後變了，片段網址跟著換（不會播到舊的） */
  version: string;
  accountId: string;
  run: (command: StudioCommand) => Promise<CommandResult>;
};

type Last = { command: StudioCommand; result: CommandResult } | null;

/**
 * 工作室的一套題組（或完整考卷）：
 * - 上面：打包、聽錄音作答的狀態與按鈕，打包會被擋的原因，對不到片段的問題
 * - 審題畫面：和老師審稿頁同一份（ReviewForm 的 studio 模式，只看不審）
 * - 逐字稿一句一片：能重錄的片後面一個 ⟳（Kokoro、旁白沒有），點了才打開那一片的版本（試聽、選定、重錄）；平常和老師審稿頁一樣
 */
export function StudioSetView({
  view,
  audioUrl,
  takeUrlBase,
  auditionUrlBase,
  version,
  accountId,
  run,
}: Props) {
  const t = useTranslations("studio");
  const [pending, start] = useTransition();
  const [last, setLast] = useState<Last>(null);
  /** 打開編輯框的那一片 */
  const [open, setOpen] = useState<string | null>(null);

  /** 正在跑的指令（重錄、選版的進度和結果顯示在那一片旁邊，換聲音的在那個角色底下，不是頁面最上面） */
  const [running, setRunning] = useState<StudioCommand | null>(null);
  const execAsync = (command: StudioCommand) =>
    new Promise<CommandResult>((resolve) =>
      start(async () => {
        setLast(null);
        setRunning(command);
        const result = await run(command);
        setRunning(null);
        setLast({ command, result });
        resolve(result);
      }),
    );
  const exec = (command: StudioCommand) => void execAsync(command);
  const sliceOf = (c: StudioCommand | null | undefined) =>
    c && (c.kind === "retake" || c.kind === "pick") ? c.slice : null;
  const roleOf = (c: StudioCommand | null | undefined) =>
    c && (c.kind === "audition" || c.kind === "revoice") ? roleKey(c) : null;
  /** 結果顯示在頁面最上面的指令（打包、聽錄音作答） */
  const isTop = (c: StudioCommand | null | undefined) =>
    sliceOf(c) === null && roleOf(c) === null;

  // ---------- 片段播放器（同一時間只有一個在出聲） ----------
  const takeRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState<PlayingTake>(null);
  const stopTake = () => {
    takeRef.current?.pause();
    setPlaying(null);
  };
  const playTake = (player: MainPlayer, slice: string, take: number) => {
    const el = takeRef.current;
    if (!el) return;
    player.pauseMain();
    el.src = `${takeUrlBase}/${slice}/${take}?v=${version}`;
    el.play().catch(() => setPlaying(null));
    setPlaying({ slice, take });
  };
  // 重錄、選版之後錄音換了：停掉正在播的舊版本
  const [shownVersion, setShownVersion] = useState(view.audioVersion);
  if (shownVersion !== view.audioVersion) {
    setShownVersion(view.audioVersion);
    setPlaying(null);
  }
  useEffect(() => takeRef.current?.pause(), [view.audioVersion]);

  const slices = view.slices;
  const issues = useMemo(
    () => issuesOf(slices ?? [], view.listen),
    [slices, view.listen],
  );
  // 只列能處理的（能重錄的片段）；Kokoro 念的被標了也沒辦法換
  const flagged = (slices ?? []).filter(
    (s) => !s.gone && retakeBlock(s) === null && issues.bySlice.has(s.id),
  );
  const jump = (id: string) => {
    const turn = slices?.find((s) => s.id === id)?.turn;
    if (turn)
      document
        .querySelector(`[data-turn="${CSS.escape(turn)}"]`)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
    setOpen(id);
  };

  const canBundle = view.bundle.state !== "exam_only" && view.review !== null;
  const canListen = view.review !== null;

  return (
    <div className="grid gap-6">
      <audio
        ref={takeRef}
        preload="none"
        onEnded={() => setPlaying(null)}
        onError={() => setPlaying(null)}
        className="hidden"
      />

      <section className="grid gap-3 rounded-2xl border border-border bg-surface p-4 text-sm">
        <div className="grid gap-2 sm:grid-cols-2">
          <div className="grid gap-1">
            <b>{t("bundle.title")}</b>
            <span data-bundle-state={view.bundle.state}>
              {t(`bundle.state.${view.bundle.state}`)}
            </span>
            {view.bundle.problems.length > 0 && (
              <ul className="list-inside list-disc text-destructive">
                {view.bundle.problems.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            )}
            {canBundle && (
              <div className="grid justify-items-start gap-1">
                <Button
                  size="sm"
                  disabled={pending}
                  onClick={() => exec({ kind: "bundle", id: view.id })}
                >
                  {view.exams.length > 0
                    ? t("bundle.runWithExams", { count: view.exams.length })
                    : t("bundle.run")}
                </Button>
                {view.exams.length > 0 && (
                  <span className="text-muted-foreground">
                    {t("bundle.withExams", { ids: view.exams.join("、") })}
                  </span>
                )}
              </div>
            )}
          </div>
          <div className="grid gap-1">
            <b>{t("listen.title")}</b>
            <span>
              {view.listen === null
                ? t("listen.none")
                : view.listen.stale
                  ? t("listen.stale")
                  : t("listen.fresh", {
                      count: view.listen.wrong.length + view.listen.unclear.length,
                    })}
            </span>
            {canListen && (
              <div>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={pending}
                  onClick={() => exec({ kind: "listen", id: view.id })}
                >
                  {view.listen === null ? t("listen.run") : t("listen.rerun")}
                </Button>
              </div>
            )}
          </div>
        </div>
        {pending && isTop(running) && <Alert>{t("running")}</Alert>}
        {last && isTop(last.command) && <CommandMessage last={last} />}
        {view.stages.some((s) => s.state !== "ok") && (
          <details>
            <summary className="cursor-pointer text-muted-foreground">
              {t("stages.title", {
                count: view.stages.filter((s) => s.state !== "ok").length,
              })}
            </summary>
            <ul className="mt-1 grid gap-0.5">
              {view.stages
                .filter((s) => s.state !== "ok")
                .map((s) => (
                  <li key={s.stage}>
                    {s.stage}：{t(`stages.state.${s.state}`)} {s.reason}
                  </li>
                ))}
            </ul>
          </details>
        )}
        {(flagged.length > 0 || issues.unplaced.length > 0) && (
          <div className="grid gap-1">
            <b>{t("issues.title")}</b>
            <ul className="grid gap-0.5">
              {flagged.map((s) => (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => jump(s.id)}
                    className="font-semibold text-primary-hover underline"
                  >
                    {s.id}
                  </button>{" "}
                  {(issues.bySlice.get(s.id) ?? []).map((i, k) => (
                    <span key={k} className="mr-2">
                      <IssueText issue={i} />
                    </span>
                  ))}
                </li>
              ))}
              {issues.unplaced.map((i, k) => (
                <li key={`u${k}`}>
                  {t("issues.wholeSet")} <IssueText issue={i} />
                </li>
              ))}
            </ul>
          </div>
        )}
        {view.roles && view.roles.length > 0 && (
          <RoleVoices
            id={view.id}
            roles={view.roles}
            auditionUrlBase={auditionUrlBase}
            busy={pending}
            run={execAsync}
            status={(key) =>
              pending && running && roleOf(running) === key ? (
                <Alert>{t(`roles.running.${running.kind}`)}</Alert>
              ) : last && roleOf(last.command) === key ? (
                <CommandMessage last={last} />
              ) : null
            }
          />
        )}
        {view.voices.length > 0 && (
          <NarratorVoices
            voices={view.voices}
            fullExam={view.review?.fullPaper != null}
          />
        )}
      </section>

      {view.invalid.length > 0 && (
        <Alert
          tone="error"
          items={[
            t("invalid"),
            ...view.invalid.map((x) => `${x.path || "(root)"}: ${x.message}`),
          ]}
        />
      )}
      {view.review === null && view.invalid.length === 0 && (
        <Alert>
          {view.missing?.code === "exam_only"
            ? t("missing.examOnly")
            : t("missing.files", { files: view.missing?.files.join(", ") ?? "" })}
        </Alert>
      )}

      {view.review && (
        <ReviewForm
          view={view.review}
          audioUrl={audioUrl}
          accountId={accountId}
          studio={{
            onMainPlay: stopTake,
            panel: () =>
              slices ? null : (
                <Alert>
                  {view.kind === "exam" ? t("slices.noneExam") : t("slices.noneOld")}
                </Alert>
              ),
            turnText: slices
              ? (turnId, _text, player) => {
                  const mine = slices.filter((s) => !s.gone && s.turn === turnId);
                  if (mine.length === 0) return null;
                  const current = sliceAt(slices, player.now);
                  return mine.map((s) => (
                    <span key={s.id}>
                      <span
                        className={
                          current === s.id || open === s.id
                            ? "rounded bg-primary-soft"
                            : ""
                        }
                      >
                        {s.text}
                      </span>
                      {/* 不能重錄的（Kokoro 每次念的都一樣、旁白）只有一版，沒什麼好操作：不放按鈕 */}
                      {retakeBlock(s) === null && (
                        <button
                          type="button"
                          onClick={() => setOpen(open === s.id ? null : s.id)}
                          aria-label={t("slices.edit", { id: s.id })}
                          title={t("slices.edit", { id: s.id })}
                          className="mx-1 rounded px-1 align-middle text-xl leading-none text-primary-hover hover:bg-primary-soft"
                        >
                          ⟳
                          {issues.bySlice.has(s.id) && (
                            <span className="text-destructive">⚠</span>
                          )}
                        </button>
                      )}{" "}
                    </span>
                  ));
                }
              : undefined,
            turnExtra: slices
              ? (turnId, player) => {
                  const s = slices.find((x) => x.id === open && x.turn === turnId);
                  return (
                    s && (
                      <SliceEditor
                        s={s}
                        issues={issues.bySlice.get(s.id) ?? []}
                        playing={playing}
                        busy={pending}
                        onPlay={(id, n) => playTake(player, id, n)}
                        onStop={stopTake}
                        onRetake={(id) =>
                          exec({ kind: "retake", id: view.id, slice: id })
                        }
                        onPick={(id, n) =>
                          exec({ kind: "pick", id: view.id, slice: id, take: n })
                        }
                        onClose={() => setOpen(null)}
                        status={
                          pending && sliceOf(running) === s.id ? (
                            <Alert>{t(`slices.running.${running?.kind}`)}</Alert>
                          ) : last && sliceOf(last.command) === s.id ? (
                            <CommandMessage last={last} />
                          ) : null
                        }
                      />
                    )
                  );
                }
              : undefined,
          }}
        />
      )}
    </div>
  );
}

function CommandMessage({ last }: { last: NonNullable<Last> }) {
  const t = useTranslations("studio");
  const r = last.result;
  const text = r.ok
    ? r.exams.length > 0
      ? t("command.done.bundleWithExams", { ids: r.exams.join("、") })
      : t(`command.done.${last.command.kind}`)
    : r.reason === "failed"
      ? r.exam
        ? t("command.failedExam", { id: r.exam })
        : t("command.failed")
      : t(`command.${r.reason}`);
  // 成功只說結果；出題工具印的過程（每一句、合併音檔…）只在失敗時給，看得出卡在哪
  const output = !r.ok && r.reason === "failed" ? r.output : null;
  return (
    <div className="grid gap-2" data-command-result={r.ok ? "ok" : r.reason}>
      <Alert tone={r.ok ? "info" : "error"}>{text}</Alert>
      {output && (
        <pre className="max-h-60 overflow-auto rounded-lg bg-muted px-3 py-2 text-xs whitespace-pre-wrap">
          {output}
        </pre>
      )}
    </div>
  );
}
