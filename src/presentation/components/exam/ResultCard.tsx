"use client";

import { useTranslations } from "next-intl";
import type {
  AudioClip,
  QuestionResultView,
  ResultPrompt,
} from "@/application/exam/examResult";
import type { ChoiceOption } from "@/application/exam/paperView";
import { choiceOptionTone } from "@/presentation/lib/resultCard";
import { splitQuote } from "@/presentation/lib/quote";
import { Button } from "@/presentation/components/ui/Button";

/** 單選、配對的答案是字母：補上選項內容（對不到就只寫字母） */
function withOption(answer: string, options: ChoiceOption[] | null): string {
  const key = answer.trim().toLowerCase();
  const hit = options?.find((o) => o.key.toLowerCase() === key);
  return hit ? `${hit.key} — ${hit.text}` : answer;
}

const sameKey = (a: string | null, b: string) =>
  a !== null && a.trim().toLowerCase() === b.toLowerCase();

/** 題目：填空畫那一列（這一題的空格標亮），單選畫題幹，配對畫項目 */
function Prompt({ prompt, questionId }: { prompt: ResultPrompt; questionId: string }) {
  if (prompt.kind === "choice") return <p>{prompt.stem}</p>;
  if (prompt.kind === "matching") return <p>{prompt.text}</p>;
  return (
    <div>
      {prompt.heading && (
        <p className="text-xs text-muted-foreground">{prompt.heading}</p>
      )}
      <p>
        {prompt.label && <span className="mr-1">{prompt.label}:</span>}
        {prompt.parts.map((p, i) =>
          p.kind === "text" ? (
            <span key={i}>{p.text} </span>
          ) : p.questionId === questionId ? (
            <span
              key={i}
              className="mr-1 inline-block min-w-12 rounded bg-primary-soft px-1 text-center"
            >
              ＿＿
            </span>
          ) : (
            <span key={i} className="mr-1 text-muted-foreground">
              ({p.number})
            </span>
          ),
        )}
      </p>
    </div>
  );
}

/** 這一題的錄音狀態：沒在播、載入中（還沒出聲）、播放中、讀不到 */
export type LineAudioStatus = "idle" | "loading" | "playing" | "failed";

/**
 * 聽答案那句（#410）：沒在播是「▶ 聽這一句」，按了還沒出聲是「載入中…」，播放中是「■ 停止」。
 * ▶ 後面的 U+FE0E：iPhone 才不會畫成彩色表情符號。
 */
function LineButton({
  number,
  status,
  onToggle,
}: {
  number: number;
  status: LineAudioStatus;
  onToggle: () => void;
}) {
  const t = useTranslations();
  const [icon, action] =
    status === "loading"
      ? [null, t("common.loading")]
      : status === "playing"
        ? ["■", t("result.stopLine")]
        : ["▶\uFE0E", t("result.playLine")];
  return (
    <Button
      variant="secondary"
      size="sm"
      touch
      className="min-w-34 shrink-0"
      aria-label={t("result.lineAria", { n: number, action })}
      onClick={onToggle}
    >
      {icon && <span aria-hidden="true">{icon}</span>}
      {action}
    </Button>
  );
}

/**
 * 逐字稿與依據（#336）：依據那一句（說話者＋整句），引文標亮；引文對不到句子就另外列出。
 * 標題那一列放播放按鈕（#410）；沒有那句的起訖就不畫。
 */
function Evidence({
  evidence,
  number,
  audioStatus,
  onToggleLine,
}: {
  evidence: NonNullable<QuestionResultView["evidence"]>;
  number: number;
  audioStatus: LineAudioStatus;
  onToggleLine: (clip: AudioClip) => void;
}) {
  const t = useTranslations();
  const parts = splitQuote(evidence.text, evidence.quote);
  const { clip } = evidence;
  return (
    <div className="grid gap-1 border-t border-border pt-3 text-sm">
      <div className="flex items-center justify-between gap-3">
        <p className="text-muted-foreground">{t("result.transcript")}</p>
        {clip && (
          <LineButton
            number={number}
            status={audioStatus}
            onToggle={() => onToggleLine(clip)}
          />
        )}
      </div>
      {audioStatus === "failed" && (
        <p role="alert" className="text-right text-destructive">
          {t("result.lineFailed")}
        </p>
      )}
      <p>
        <b className="mr-1">{evidence.speaker}:</b>
        {parts ? (
          <>
            {parts.before}
            <mark className="rounded bg-primary-soft px-0.5 text-foreground">
              {parts.match}
            </mark>
            {parts.after}
          </>
        ) : (
          evidence.text
        )}
      </p>
      {!parts && (
        <p>
          <span className="mr-1 text-muted-foreground">{t("result.evidence")}</span>
          {evidence.quote}
        </p>
      )}
    </div>
  );
}

/**
 * 結果卡：一題一張（手機優先，一欄由上而下）。
 * 題號與對錯 → 題目 → 單選的選項 → 你的答案 → 正解 → 逐字稿與依據（後兩項伺服器有給才畫）。
 * 錄音由 ExamResult 的播放器放，卡片只收這一題的狀態和切換函式（#410）。
 */
export function ResultCard({
  r,
  audioStatus,
  onToggleLine,
}: {
  r: QuestionResultView;
  audioStatus: LineAudioStatus;
  onToggleLine: (clip: AudioClip) => void;
}) {
  const t = useTranslations();
  const options = r.prompt && r.prompt.kind !== "form" ? r.prompt.options : null;
  return (
    <li
      className={`grid gap-3 rounded-2xl border border-l-4 border-border bg-surface p-4 ${
        r.correct ? "border-l-accent" : "border-l-destructive"
      }`}
    >
      <p className="flex items-center gap-2 font-semibold">
        <span>{t("result.questionNumber", { n: r.number })}</span>
        <span className={r.correct ? "text-accent" : "text-destructive"}>
          {r.correct ? `✓ ${t("result.correct")}` : `✗ ${t("result.wrong")}`}
        </span>
      </p>

      {r.prompt && <Prompt prompt={r.prompt} questionId={r.questionId} />}

      {r.prompt?.kind === "choice" && (
        <ul className="grid gap-1 text-sm">
          {r.prompt.options.map((o) => {
            const mine = sameKey(r.given, o.key);
            const right = sameKey(r.expected, o.key);
            const tone = choiceOptionTone(mine, right, r.correct);
            return (
              <li
                key={o.key}
                className={`flex gap-2 rounded-lg px-2 py-1 ${
                  tone === "correct"
                    ? "bg-accent-soft"
                    : tone === "wrong"
                      ? "bg-destructive/10"
                      : ""
                }`}
              >
                <span className="font-semibold">{o.key}</span>
                <span className="flex-1">{o.text}</span>
                {mine && (
                  <span className="text-xs text-muted-foreground">
                    {t("result.yourAnswer")}
                  </span>
                )}
                {right && (
                  <span className="text-xs text-muted-foreground">
                    {t("result.correctAnswer")}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="text-muted-foreground">{t("result.yourAnswer")}</dt>
        <dd className={r.given ? undefined : "text-muted-foreground"}>
          {r.given ? withOption(r.given, options) : t("result.blank")}
        </dd>
        {r.expected !== null && (
          <>
            <dt className="text-muted-foreground">{t("result.correctAnswer")}</dt>
            <dd>
              {withOption(r.expected, options)}
              {r.accepted.length > 0 && (
                <span className="ml-2 text-muted-foreground">
                  {t("result.accepted", {
                    list: r.accepted.join(t("common.listSeparator")),
                  })}
                </span>
              )}
            </dd>
          </>
        )}
      </dl>
      {r.evidence && (
        <Evidence
          evidence={r.evidence}
          number={r.number}
          audioStatus={audioStatus}
          onToggleLine={onToggleLine}
        />
      )}
    </li>
  );
}
