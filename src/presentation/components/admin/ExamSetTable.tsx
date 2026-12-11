"use client";

import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetListRow } from "@/application/examSet/listExamSets";
import { statusTagsOf } from "@/domain/examSet/statusTags";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Button, ButtonLink } from "@/presentation/components/ui/Button";
import { ACCESS_ORDER } from "@/presentation/lib/examSetLabels";
import { InfoTip } from "@/presentation/components/ui/InfoTip";
import { StatusTags } from "./StatusTags";
import { FullExamBadge } from "./FullExamBadge";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { Table, Td, Th, Tr } from "@/presentation/components/ui/Table";
import { LocalTime } from "@/presentation/components/ui/LocalTime";
import { versionHintOf, versionLabel } from "@/presentation/lib/examSetVersion";
import { LocaleAnchor } from "@/presentation/components/LocaleLink";

type Props = {
  sets: ExamSetListRow[];
  /** 有套用過濾條件：沒資料時顯示「沒有符合條件」而不是「還沒有題組」 */
  filtered?: boolean;
  /** 有「設定考卷開放對象」權限才給，沒給就只顯示不能改 */
  setAccessAction?: (formData: FormData) => Promise<void>;
  /** 目前公開的題組（全站只有一張）；設別張為公開前會提示要取代它 */
  publicSetId?: string;
  /** 有刪除權限才給：每行出現勾選框，表格上方可以刪除選取的題組 */
  deleteAction?: (formData: FormData) => Promise<void>;
  /** 每套被寫過幾次（刪除確認用） */
  attemptCounts?: Record<string, number>;
  /** 本機工作室開著、而且是管理員才是 true：每行多一個「修改」（#291） */
  editable?: boolean;
};

const DELETE_FORM = "delete-sets";

/** 目前選中的那一格的顏色 */
const ACCESS_ACTIVE: Record<ExamSet["access"], string> = {
  unlisted: "bg-muted font-semibold text-foreground",
  members: "bg-primary font-semibold text-primary-foreground",
  public: "bg-accent font-semibold text-accent-foreground",
};

export function ExamSetTable({
  sets,
  filtered,
  setAccessAction,
  publicSetId,
  deleteAction,
  attemptCounts = {},
  editable = false,
}: Props) {
  const t = useTranslations();
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  if (sets.length === 0)
    return <EmptyState>{t(filtered ? "sets.noMatch" : "sets.empty")}</EmptyState>;

  // 篩選改變後，畫面上已經沒有的題組不算進選取
  const chosen = sets.filter((s) => selected.has(s.setId)).map((s) => s.setId);
  const allChosen = chosen.length === sets.length;
  const toggle = (setId: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(setId)) next.delete(setId);
      else next.add(setId);
      return next;
    });

  return (
    <>
      {deleteAction && (
        <form
          id={DELETE_FORM}
          action={deleteAction}
          className="mb-3 flex justify-end"
          onSubmit={(e) => {
            const taken = chosen.filter((id) => (attemptCounts[id] ?? 0) > 0).length;
            if (
              !window.confirm(
                t("sets.deleteSelectedConfirm", { count: chosen.length, taken }),
              )
            )
              e.preventDefault();
          }}
        >
          <Button
            type="submit"
            variant="dangerSecondary"
            size="sm"
            disabled={chosen.length === 0}
          >
            {t("sets.deleteSelected", { count: chosen.length })}
          </Button>
        </form>
      )}
      <Table
        head={
          <>
            {deleteAction && (
              <Th>
                <input
                  type="checkbox"
                  aria-label={t("sets.selectAll")}
                  checked={allChosen}
                  onChange={() =>
                    setSelected(allChosen ? new Set() : new Set(sets.map((s) => s.setId)))
                  }
                />
              </Th>
            )}
            <Th>{t("sets.colSet")}</Th>
            <Th>{t("sets.colTitle")}</Th>
            <Th>{t("sets.colCount")}</Th>
            <Th>{t("sets.colVersion")}</Th>
            <Th>{t("sets.colStatus")}</Th>
            <Th>{t("sets.colAccess")}</Th>
            <Th>{t("sets.colUploaded")}</Th>
            {editable && <Th className="whitespace-nowrap">{t("sets.colEdit")}</Th>}
          </>
        }
      >
        {sets.map((s) => (
          <Tr key={s.setId}>
            {deleteAction && (
              <Td>
                <input
                  type="checkbox"
                  form={DELETE_FORM}
                  name="setId"
                  value={s.setId}
                  aria-label={t("sets.select", { setId: s.setId })}
                  checked={selected.has(s.setId)}
                  onChange={() => toggle(s.setId)}
                />
              </Td>
            )}
            <Td className="font-mono whitespace-nowrap">
              <LocaleAnchor
                href={`/admin/sets/${s.setId}`}
                className="text-primary underline"
              >
                {s.setId}
              </LocaleAnchor>
              {s.schemaVersion === 3 && <FullExamBadge />}
            </Td>
            <Td>{s.title}</Td>
            <Td className="whitespace-nowrap">{s.questionCount}</Td>
            <Td className="whitespace-nowrap">
              <span
                title={t(`sets.versionHint.${versionHintOf(s)}`)}
                className={`rounded-full px-2 py-0.5 font-mono text-xs ${
                  versionHintOf(s) !== "noTranscript"
                    ? "bg-accent-soft text-accent-hover"
                    : "bg-muted text-muted-foreground"
                }`}
              >
                {versionLabel(s)}
              </span>
            </Td>
            <Td>
              <StatusTags tags={statusTagsOf(s)} />
            </Td>
            <Td>
              {setAccessAction ? (
                <form
                  action={setAccessAction}
                  className="inline-flex overflow-hidden rounded-full ring-1 ring-border ring-inset"
                >
                  <input type="hidden" name="setId" value={s.setId} />
                  {ACCESS_ORDER.map((a) => {
                    const current = a === s.access;
                    const button = (
                      <button
                        key={a}
                        type="submit"
                        name="access"
                        value={a}
                        disabled={current}
                        aria-pressed={current}
                        onClick={(e) => {
                          if (
                            a === "public" &&
                            publicSetId &&
                            publicSetId !== s.setId &&
                            !window.confirm(
                              t("sets.confirmReplacePublic", { setId: publicSetId }),
                            )
                          )
                            e.preventDefault();
                        }}
                        title={t(`examSet.accessHint.${a}`)}
                        className={`py-1 text-xs whitespace-nowrap transition-colors ${
                          current
                            ? ACCESS_ACTIVE[a]
                            : "text-muted-foreground hover:bg-muted hover:text-foreground"
                        } ${current && unlisting(s) ? "pr-1 pl-3" : "px-3"}`}
                      >
                        {t(`examSet.access.${a}`)}
                      </button>
                    );
                    if (!(current && unlisting(s))) return button;
                    // 下架中（#364）：ⓘ 放在「下架」按鈕裡、文字後面。ⓘ 本身是按鈕，不能包在按鈕裡，
                    // 所以用同底色的外框把兩個並排，看起來是同一顆
                    return (
                      <span
                        key={a}
                        className={`inline-flex items-center pr-2 ${ACCESS_ACTIVE[a]}`}
                      >
                        {button}
                        <UnlistingTip s={s} />
                      </span>
                    );
                  })}
                </form>
              ) : (
                <span
                  className="inline-flex items-center gap-1 whitespace-nowrap"
                  title={t(`examSet.accessHint.${s.access}`)}
                >
                  {t(`examSet.access.${s.access}`)}
                  {unlisting(s) && <UnlistingTip s={s} />}
                </span>
              )}
              {unlisting(s) && (
                <span className="mt-1 block text-xs whitespace-nowrap text-muted-foreground">
                  {t("sets.unlisting")}
                </span>
              )}
            </Td>
            <Td className="whitespace-nowrap text-muted-foreground">
              <LocalTime value={s.uploadedAt} />
            </Td>
            {editable && (
              <Td>
                <ButtonLink
                  href={`/admin/sets/${s.setId}/edit`}
                  size="xs"
                  variant="secondary"
                >
                  {t("sets.edit")}
                </ButtonLink>
              </Td>
            )}
          </Tr>
        ))}
      </Table>
    </>
  );
}

/** 下架中（#364）：下架未滿等待時間，還不能同編號覆蓋。已下架不另外標示 */
function unlisting(s: ExamSetListRow): boolean {
  return s.listing === "unlisting";
}

/** 下架中的 ⓘ：說明為什麼還不能覆蓋、還要幾分鐘（分鐘數伺服器算好） */
function UnlistingTip({ s }: { s: ExamSetListRow }) {
  const t = useTranslations();
  return (
    <InfoTip label={t("common.moreInfo")}>
      {t("sets.unlistingHint", { minutes: s.overwriteInMinutes ?? 0 })}
    </InfoTip>
  );
}
