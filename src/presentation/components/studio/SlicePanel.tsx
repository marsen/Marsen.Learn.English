"use client";

import { useTranslations } from "next-intl";
import type { IssueMap, SliceIssue } from "@/domain/studio/issues";
import type { Pace } from "@/domain/studio/pace";
import {
  pickBlock,
  retakeBlock,
  sliceAt,
  type Slice,
  type Take,
} from "@/domain/studio/slice";
import { Button } from "@/presentation/components/ui/Button";
import { clock } from "@/presentation/lib/reviewTime";

/** 正在播的片段版本 */
export type PlayingTake = { slice: string; take: number } | null;

type Props = {
  slices: Slice[];
  pace: ReadonlyMap<string, Pace>;
  issues: IssueMap;
  /** 主錄音播到第幾秒（標出正在播哪一片） */
  now: number;
  playing: PlayingTake;
  onPlay: (slice: string, take: number) => void;
  onStop: () => void;
  /** 有指令在跑（重錄、選版、打包…）：按鈕都不能按 */
  busy: boolean;
  onRetake: (slice: string) => void;
  onPick: (slice: string, take: number) => void;
  /** 剛從問題清單跳過來的那一片：框起來 */
  focus: string | null;
};

/** 片段在清單裡的錨點 */
export const sliceAnchor = (id: string) => `slice-${id}`;

/**
 * 片段清單（story 06 AC-5～8、story 09）：照播放順序列出每一片，按播放只播這一片；
 * 每片的語速、錄音檢查與聽錄音作答的問題；展開看所有版本，並排試聽、選定、重錄。
 */
export function SlicePanel(p: Props) {
  const t = useTranslations("studio.slices");
  const shown = p.slices.filter((s) => !s.gone);
  const gone = p.slices.filter((s) => s.gone);
  const current = sliceAt(shown, p.now);

  return (
    <section
      data-slice-panel
      className="grid gap-3 rounded-2xl border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 className="text-lg font-semibold">{t("title")}</h2>
        <span className="text-sm text-muted-foreground">
          {t("count", { count: shown.length })}
        </span>
        {p.playing && (
          <Button size="xs" variant="secondary" className="ml-auto" onClick={p.onStop}>
            ■ {t("stop")}
          </Button>
        )}
      </div>
      <p className="text-sm text-muted-foreground">{t("hint")}</p>
      <ol className="grid gap-1.5 text-sm">
        {shown.map((s) => (
          <SliceRow
            {...p}
            key={s.id}
            s={s}
            rowPace={p.pace.get(s.id) ?? null}
            rowIssues={p.issues.bySlice.get(s.id) ?? []}
            current={current === s.id}
            focused={p.focus === s.id}
          />
        ))}
      </ol>
      {gone.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {t("gone", { ids: gone.map((s) => s.id).join(", ") })}
        </p>
      )}
    </section>
  );
}

function SliceRow({
  s,
  rowPace: pace,
  rowIssues: issues,
  current,
  focused,
  playing,
  onPlay,
  busy,
  onRetake,
  onPick,
}: Props & {
  s: Slice;
  rowPace: Pace | null;
  rowIssues: SliceIssue[];
  current: boolean;
  focused: boolean;
}) {
  const t = useTranslations("studio.slices");
  const block = retakeBlock(s);
  const isPlaying = (n: number) => playing?.slice === s.id && playing.take === n;
  return (
    <li
      id={sliceAnchor(s.id)}
      data-slice={s.id}
      className={`grid scroll-mt-40 gap-1 rounded-lg px-2 py-1.5 ${current ? "bg-primary-soft" : ""} ${focused ? "ring-2 ring-primary ring-inset" : ""}`}
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Button
          size="xs"
          variant={isPlaying(s.selected) ? "primary" : "secondary"}
          aria-label={t("play", { id: s.id })}
          onClick={() => onPlay(s.id, s.selected)}
        >
          ▶ {s.id}
        </Button>
        <span className="text-xs text-muted-foreground">
          {t(`kind.${s.kind}`)} · {s.speaker}（{s.voice}，{s.engine}） · {clock(s.start)}–
          {clock(s.end)} · {t("seconds", { s: (s.end - s.start).toFixed(1) })}
        </span>
        {pace && (
          <span
            className={`text-xs ${pace.flag ? "font-semibold text-destructive" : "text-muted-foreground"}`}
          >
            {pace.wpm === null ? t("paceSkipped") : t("pace", { wpm: pace.wpm })}
            {pace.flag &&
              ` ${t(`paceFlag.${pace.flag}`, { median: Math.round(pace.speakerMedian ?? 0) })}`}
          </span>
        )}
        {s.long && <span className="text-xs text-muted-foreground">{t("long")}</span>}
      </div>
      <p className="min-w-0 break-words">{s.text}</p>
      {issues.map((i, k) => (
        <p key={k} className="text-xs text-destructive">
          ⚠ <IssueText issue={i} />
        </p>
      ))}
      <details className="text-xs">
        <summary className="cursor-pointer text-muted-foreground">
          {t("takes", { count: s.takes.length, selected: s.selected })}
        </summary>
        <ul className="mt-1 grid gap-1.5 sm:grid-cols-2">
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
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button
            size="xs"
            variant="secondary"
            disabled={busy || block !== null}
            onClick={() => onRetake(s.id)}
          >
            {t("retake")}
          </Button>
          <span className="text-muted-foreground">
            {block ? t(`retakeBlock.${block}`) : t("retakeHint")}
          </span>
        </div>
      </details>
    </li>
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
          take.seed !== null && t("seed", { seed: take.seed }),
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
