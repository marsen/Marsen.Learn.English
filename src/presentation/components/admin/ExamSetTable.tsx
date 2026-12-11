"use client";

import type { ExamSet } from "@/domain/examSet/examSet";
import type { ExamSetListRow } from "@/application/examSet/listExamSets";
import type { BundlePathsResult } from "@/application/studio/bundlePaths";
import { statusTagsOf } from "@/domain/examSet/statusTags";
import { useState, useTransition } from "react";
import { Alert } from "@/presentation/components/ui/Alert";
import { useTranslations } from "next-intl";
import { Button, ButtonLink } from "@/presentation/components/ui/Button";
import { ACCESS_ORDER } from "@/presentation/lib/examSetLabels";
import { InfoTip } from "@/presentation/components/ui/InfoTip";
import { UnlistFuse } from "./UnlistFuse";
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
  /** 本機工作室開著、而且是管理員才給：複製勾選題組的打包成品資料夾路徑（#328） */
  bundlePathsAction?: (setIds: string[]) => Promise<BundlePathsResult>;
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
  bundlePathsAction,
}: Props) {
  const t = useTranslations();
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [copied, setCopied] = useState<CopyOutcome | null>(null);
  const [copying, startCopy] = useTransition();
  const selectable = Boolean(deleteAction || bundlePathsAction);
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

  // 剪貼簿在瀏覽器端寫：伺服器端只回路徑，多套一行一個
  const copyPaths = (action: NonNullable<Props["bundlePathsAction"]>) =>
    startCopy(async () => {
      setCopied(null);
      const result = await action(chosen);
      const written =
        result.ok &&
        (await navigator.clipboard.writeText(result.paths.join("\n")).then(
          () => true,
          () => false,
        ));
      setCopied({ result, written });
    });

  return (
    <>
      {selectable && (
        <div className="mb-3 flex justify-end gap-2">
          {bundlePathsAction && (
            <>
              <span className="self-center text-xs text-muted-foreground">
                {t("sets.copyPaths.hint")}
              </span>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={chosen.length === 0 || copying}
                onClick={() => copyPaths(bundlePathsAction)}
              >
                {copying
                  ? t("sets.copyPaths.running")
                  : t("sets.copyPaths.button", { count: chosen.length })}
              </Button>
            </>
          )}
          {deleteAction && (
            <form
              id={DELETE_FORM}
              action={deleteAction}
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
        </div>
      )}
      {copied && <CopyMessage {...copied} />}
      <Table
        head={
          <>
            {selectable && (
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
            {selectable && (
              <Td>
                <input
                  type="checkbox"
                  form={deleteAction ? DELETE_FORM : undefined}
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
                  // 不用 overflow-hidden 切圓角：會把「下架」ⓘ 的說明泡泡切掉（#364）；圓角改給頭尾兩顆
                  className="inline-flex rounded-full ring-1 ring-border ring-inset"
                >
                  <input type="hidden" name="setId" value={s.setId} />
                  {ACCESS_ORDER.map((a, i) => {
                    const current = a === s.access;
                    const round =
                      i === 0
                        ? "rounded-l-full"
                        : i === ACCESS_ORDER.length - 1
                          ? "rounded-r-full"
                          : "";
                    const button = (label: string) => (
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
                        className={
                          a === "unlisted"
                            ? // 底色交給外框（火藥線），按鈕只管文字
                              `py-1 pr-1 pl-3 text-xs whitespace-nowrap ${
                                current
                                  ? "font-semibold text-foreground"
                                  : "text-muted-foreground hover:text-foreground"
                              }`
                            : `px-3 py-1 text-xs whitespace-nowrap transition-colors ${round} ${
                                current
                                  ? ACCESS_ACTIVE[a]
                                  : "text-muted-foreground hover:bg-muted hover:text-foreground"
                              }`
                        }
                      >
                        {label}
                      </button>
                    );
                    if (a !== "unlisted") return button(t(`examSet.access.${a}`));
                    // 「下架」一直帶 ⓘ（#364）：說明下架後要等一段時間才能同編號覆蓋。
                    // ⓘ 本身是按鈕，不能包在按鈕裡，所以用外框把兩個並排，看起來是同一顆；
                    // 外框也是火藥線：下架中藍底、灰色從右往左吃掉，燒完文字換回「下架」
                    return (
                      <UnlistFuse
                        // 每次下架（下架時間不同）都重新掛上，火藥線從頭燒；不然上架再下架會沿用上一次燒完的狀態
                        key={`${a}-${s.unlistedAt ? new Date(s.unlistedAt).getTime() : "none"}`}
                        progress={current ? s.unlisting : null}
                        idleClassName={current ? ACCESS_ACTIVE[a] : "hover:bg-muted"}
                        className={`pr-2 ${round}`}
                      >
                        {(fusing) => (
                          <>
                            {button(
                              fusing ? t("sets.unlisting") : t(`examSet.access.${a}`),
                            )}
                            <UnlistingTip />
                          </>
                        )}
                      </UnlistFuse>
                    );
                  })}
                </form>
              ) : (
                <span
                  className="inline-flex items-center gap-1 whitespace-nowrap"
                  title={t(`examSet.accessHint.${s.access}`)}
                >
                  {t(`examSet.access.${s.access}`)}
                  {s.access === "unlisted" && <UnlistingTip />}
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

/** 「下架」的 ⓘ（#364）：下架後要等一段時間才能同編號覆蓋（不寫剩幾分鐘，上傳被擋時的訊息才寫） */
function UnlistingTip() {
  const t = useTranslations();
  return <InfoTip label={t("common.moreInfo")}>{t("sets.unlistingHint")}</InfoTip>;
}

type CopyOutcome = { result: BundlePathsResult; written: boolean };

/** 複製路徑的結果（#328）：成功說複製了幾個；剪貼簿寫不進去就把路徑列出來；不行時列出哪幾套、為什麼（整批都沒複製） */
function CopyMessage({ result, written }: CopyOutcome) {
  const t = useTranslations("sets.copyPaths");
  if (result.ok)
    return written ? (
      <Alert className="mb-3">{t("done", { count: result.paths.length })}</Alert>
    ) : (
      <Alert
        tone="error"
        className="mb-3"
        items={[t("clipboardFailed"), ...result.paths]}
      />
    );
  if (result.reason === "notReady")
    return (
      <Alert
        tone="error"
        className="mb-3"
        items={[
          t("notReady", { count: result.sets.length }),
          ...result.sets.map((s) => t(`block.${s.block}`, { id: s.id })),
        ]}
      />
    );
  return (
    <Alert tone="error" className="mb-3">
      {t(result.reason)}
    </Alert>
  );
}
