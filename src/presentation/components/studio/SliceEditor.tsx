"use client";

import { useTranslations } from "next-intl";
import type { SliceIssue } from "@/domain/studio/issues";
import { pickBlock, retakeBlock, type Slice, type Take } from "@/domain/studio/slice";
import { Button } from "@/presentation/components/ui/Button";

/** 正在播的片段版本 */
export type PlayingTake = { slice: string; take: number } | null;

/**
 * 一句（一片）的編輯框：逐字稿裡點了這句的 ⟳ 才打開（Marsen 2026-12-06：平常畫面和原本一樣乾淨）。
 * 每一版可以試聽、選定；重錄一版（選版、重錄後出題工具自動重新組合）。
 */
export function SliceEditor({
  s,
  issues,
  playing,
  busy,
  onPlay,
  onStop,
  onRetake,
  onPick,
  onClose,
  status,
}: {
  s: Slice;
  issues: SliceIssue[];
  playing: PlayingTake;
  /** 有指令在跑（重錄、選版…）：按鈕都不能按 */
  busy: boolean;
  onPlay: (slice: string, take: number) => void;
  onStop: () => void;
  onRetake: (slice: string) => void;
  onPick: (slice: string, take: number) => void;
  onClose: () => void;
  /** 這一片的指令正在跑／跑完的結果 */
  status?: React.ReactNode;
}) {
  const t = useTranslations("studio.slices");
  const block = retakeBlock(s);
  const isPlaying = (n: number) => playing?.slice === s.id && playing.take === n;
  return (
    <div
      data-slice={s.id}
      className="mt-1 grid gap-2 rounded-lg border border-border bg-background p-2 text-xs"
    >
      <div className="flex flex-wrap items-center gap-2">
        <b>{s.text}</b>
        <span className="ml-auto flex gap-1">
          {playing?.slice === s.id && (
            <Button size="xs" variant="secondary" onClick={onStop}>
              ■ {t("stop")}
            </Button>
          )}
          <Button size="xs" variant="secondary" onClick={onClose}>
            {t("close")}
          </Button>
        </span>
      </div>
      {issues.map((i, k) => (
        <p key={k} className="text-destructive">
          ⚠ <IssueText issue={i} />
        </p>
      ))}
      <ul className="grid gap-1.5 sm:grid-cols-2">
        {s.takes.map((take) => (
          <TakeCard
            key={take.n}
            s={s}
            take={take}
            playing={isPlaying(take.n)}
            busy={busy}
            onPlay={() => onPlay(s.id, take.n)}
            onPick={() => onPick(s.id, take.n)}
          />
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="xs"
          variant="secondary"
          disabled={busy || block !== null}
          onClick={() => onRetake(s.id)}
        >
          {t("retake")}
        </Button>
        {block && (
          <span className="text-muted-foreground">{t(`retakeBlock.${block}`)}</span>
        )}
      </div>
      {status}
    </div>
  );
}

function TakeCard({
  s,
  take,
  playing,
  busy,
  onPlay,
  onPick,
}: {
  s: Slice;
  take: Take;
  playing: boolean;
  busy: boolean;
  onPlay: () => void;
  onPick: () => void;
}) {
  const t = useTranslations("studio.slices");
  const block = pickBlock(s, take.n);
  const selected = s.selected === take.n;
  return (
    <li
      className={`grid gap-1 rounded-lg border px-2 py-1.5 ${selected ? "border-primary" : "border-border"}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <b>{t("takeN", { n: take.n })}</b>
        {selected && <span className="text-primary-hover">{t("selected")}</span>}
        <Button
          size="xs"
          variant={playing ? "primary" : "secondary"}
          disabled={!take.audio}
          onClick={onPlay}
        >
          ▶
        </Button>
        {!selected && (
          <Button
            size="xs"
            variant="secondary"
            disabled={busy || block !== null}
            onClick={onPick}
          >
            {t("pick")}
          </Button>
        )}
      </div>
      <span className="text-muted-foreground">
        {[
          take.seconds !== null && t("seconds", { s: take.seconds.toFixed(1) }),
          take.ok === null ? t("noCheck") : take.ok ? t("checkOk") : t("checkFailed"),
          take.why,
        ]
          .filter(Boolean)
          .join(" · ")}
      </span>
      {take.heard && (
        <span className="text-muted-foreground">{t("heard", { text: take.heard })}</span>
      )}
      {block && block !== "selected" && (
        <span className="text-muted-foreground">{t(`pickBlock.${block}`)}</span>
      )}
    </li>
  );
}

/** 一則問題的說明：錄音檢查沒過，或聽錄音作答（第幾題、哪一條檢查） */
export function IssueText({ issue }: { issue: SliceIssue }) {
  const t = useTranslations("studio.issues");
  if (issue.kind === "check")
    return (
      <>
        {t("check", { why: issue.why ?? "" })}
        {issue.heard && ` ${t("heard", { text: issue.heard })}`}
      </>
    );
  return (
    <>
      {issue.questionNumber !== null
        ? t("listenQuestion", { n: issue.questionNumber, check: issue.check ?? "" })
        : t("listen")}{" "}
      {issue.why}
    </>
  );
}
