"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslations } from "next-intl";
import type { StudioCommand } from "@/application/studio/ports";
import type { CommandResult } from "@/application/studio/studio";
import {
  auditionKey,
  candidateState,
  roleKey,
  type RoleVoices as Row,
  type VoiceCandidate,
} from "@/domain/studio/roleVoice";
import { Alert } from "@/presentation/components/ui/Alert";
import { Button } from "@/presentation/components/ui/Button";

type Props = {
  /** 題組或完整考卷的編號 */
  id: string;
  roles: Row[];
  /** 試聽錄音網址的開頭：<auditionUrlBase>/<聲音>（完整考卷 s<段>-<聲音>） */
  auditionUrlBase: string;
  /** 工作室有指令在跑（同一套一次只跑一個） */
  busy: boolean;
  run: (command: StudioCommand) => Promise<CommandResult>;
  /** 一個角色底下顯示的進度、結果（跑的是這個角色的試聽或換聲音時） */
  status: (key: string) => ReactNode;
};

const GENDERS = ["m", "f"] as const;
const AGES = ["young", "middle", "old"] as const;

/**
 * 工作室的「角色聲音」（#327）：每個角色現在的聲音；打開能換的聲音（同口音、性別、年齡），每個都能試聽，換上只重錄這個角色。
 * 換回錄過的聲音不重念（舊錄音留在片段紀錄）。完整考卷照段列，換的是那一段的題組。
 * 試聽和整段錄音、片段同一時間只有一個在出聲：別的錄音一開始播，試聽就停。
 */
export function RoleVoices({ id, roles, auditionUrlBase, busy, run, status }: Props) {
  const t = useTranslations("studio.roles");
  const tv = useTranslations("review.voices");
  const [open, setOpen] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  /** 每次播放換一個網址（伺服器不給快取，這裡再保險一次：重錄過的試聽不會播到舊的） */
  const plays = useRef(0);

  useEffect(() => {
    const el = audioRef.current;
    const other = (e: Event) => {
      if (e.target !== el && el && !el.paused) {
        el.pause();
        setPlaying(null);
      }
    };
    document.addEventListener("play", other, true);
    return () => document.removeEventListener("play", other, true);
  }, []);

  const stop = () => {
    audioRef.current?.pause();
    setPlaying(null);
  };
  const play = (key: string) => {
    const el = audioRef.current;
    if (!el) return;
    plays.current += 1;
    el.src = `${auditionUrlBase}/${key}?v=${plays.current}`;
    setPlaying(key);
    el.play().catch(() => setPlaying(null));
  };

  const listen = async (r: Row, c: VoiceCandidate) => {
    const key = auditionKey(r.section, c.id);
    if (playing === key) return stop();
    if (c.audition) return play(key);
    stop();
    const result = await run({
      kind: "audition",
      id,
      section: r.section,
      role: r.role,
      voice: c.id,
    });
    if (result.ok) play(key);
  };

  const revoice = (r: Row, c: VoiceCandidate) => {
    setConfirm(null);
    stop();
    void run({ kind: "revoice", id, section: r.section, role: r.role, voice: c.id });
  };

  const describe = (r: Row) => {
    const { gender, age, accent } = r.voice;
    return [
      accent,
      gender && (GENDERS as readonly string[]).includes(gender)
        ? tv(`gender.${gender as (typeof GENDERS)[number]}`)
        : gender,
      age && (AGES as readonly string[]).includes(age)
        ? tv(`age.${age as (typeof AGES)[number]}`)
        : age,
    ]
      .filter(Boolean)
      .join(" · ");
  };

  return (
    <div className="grid gap-2" data-role-voices>
      <audio
        ref={audioRef}
        preload="none"
        onEnded={() => setPlaying(null)}
        onError={() => setPlaying(null)}
        className="hidden"
      />
      <b>{t("title")}</b>
      {roles.map((r) => {
        const key = roleKey(r);
        const isOpen = open === key;
        return (
          <div key={key} className="grid gap-1" data-role={key}>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <b className="text-foreground">
                {r.section === null
                  ? t("role", { role: r.role })
                  : t("sectionRole", { n: r.section, role: r.role })}
              </b>
              <span className="break-all text-foreground">{r.voice.id}</span>
              <span className="text-muted-foreground">
                {r.voice.engine} · {describe(r)}
                {r.speller && ` · ${t("speller")}`}
              </span>
              <Button
                size="xs"
                variant="secondary"
                onClick={() => {
                  setOpen(isOpen ? null : key);
                  setConfirm(null);
                }}
              >
                {isOpen ? t("close") : t("change")}
              </Button>
            </div>
            {isOpen && (
              <div className="grid gap-2 rounded-lg border border-border bg-card px-3 py-2">
                <p className="text-muted-foreground">
                  {r.speller ? t("hintSpeller") : t("hint")}
                </p>
                <ul className="grid gap-2">
                  {r.candidates.map((c) => {
                    const state = candidateState(c);
                    const audition = auditionKey(r.section, c.id);
                    return (
                      <li key={c.id} className="grid gap-1" data-candidate={c.id}>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                          <span className="font-semibold break-all text-foreground">
                            {c.id}
                          </span>
                          <span>{c.engine}</span>
                          {c.canSpell && (
                            <span>
                              {c.spellChecked ? t("canSpell") : t("canSpellUnchecked")}
                            </span>
                          )}
                          <span data-candidate-state={state}>
                            {t(`state.${state}`, { count: c.toRecord })}
                          </span>
                          <Button
                            size="xs"
                            variant="secondary"
                            disabled={busy && playing !== audition}
                            onClick={() => void listen(r, c)}
                          >
                            {playing === audition
                              ? t("stop")
                              : c.audition
                                ? t("listen")
                                : t("prepareListen")}
                          </Button>
                          {!c.current && (
                            <Button
                              size="xs"
                              disabled={busy}
                              onClick={() => setConfirm(confirm === c.id ? null : c.id)}
                            >
                              {t("use")}
                            </Button>
                          )}
                        </div>
                        {confirm === c.id && (
                          <div className="grid justify-items-start gap-2">
                            <Alert>
                              {state === "recorded"
                                ? t("confirmRecorded", { voice: c.id })
                                : t("confirm", { voice: c.id, count: c.toRecord })}
                            </Alert>
                            <div className="flex gap-2">
                              <Button
                                size="xs"
                                disabled={busy}
                                onClick={() => revoice(r, c)}
                              >
                                {t("confirmUse")}
                              </Button>
                              <Button
                                size="xs"
                                variant="secondary"
                                onClick={() => setConfirm(null)}
                              >
                                {t("cancel")}
                              </Button>
                            </div>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
            {status(key)}
          </div>
        );
      })}
    </div>
  );
}
