"use client";

import { useActionState, useState } from "react";
import type { AccountListing } from "@/application/account/manageAccounts";
import { ROLES } from "@/domain/account/role";
import {
  countByRoleFilter,
  matchesRoleFilter,
  ROLE_FILTERS,
  type RoleFilter,
} from "@/domain/account/roleFilter";
import type { AccountHoldings } from "@/domain/collection/accountHoldings";
import type { HoldingSource } from "@/domain/collection/holding";
import type { ManageFormState } from "@/presentation/components/formStates";
import { useTranslations } from "next-intl";
import { Button } from "@/presentation/components/ui/Button";
import { EmptyState } from "@/presentation/components/ui/EmptyState";
import { LocalTime } from "@/presentation/components/ui/LocalTime";
import { manageErrorText } from "@/presentation/lib/errorMessages";

type Action = (prev: ManageFormState, formData: FormData) => Promise<ManageFormState>;

function Messages({ state }: { state: ManageFormState }) {
  const t = useTranslations();
  if (state.problems?.length) {
    return (
      <span className="text-sm text-destructive">
        {state.problems
          .map((p) => manageErrorText(t, p))
          .join(t("common.problemSeparator"))}
      </span>
    );
  }
  return state.saved ? (
    <span className="text-sm text-muted-foreground">{t("common.saved")}</span>
  ) : null;
}

function RoleCheckboxes({ checked }: { checked: readonly string[] }) {
  const t = useTranslations("roles");
  return (
    <span className="flex flex-wrap gap-4">
      {ROLES.map((r) => (
        <label key={r} className="flex items-center gap-1">
          <input
            type="checkbox"
            name="roles"
            value={r}
            defaultChecked={checked.includes(r)}
          />
          {t(r)}
        </label>
      ))}
    </span>
  );
}

const SOURCE_ORDER: readonly HoldingSource[] = [
  "signup",
  "weekly",
  "perfect",
  "trial",
  "legacy",
];

/** 擁有幾份考卷、各來源幾份，展開看是哪幾份（#376） */
function Holdings({ holdings }: { holdings: AccountHoldings }) {
  const t = useTranslations();
  const breakdown = SOURCE_ORDER.filter((s) => holdings.bySource[s])
    .map((s) =>
      t("accounts.holdingsBySource", {
        source: t(`examSet.holdingSource.${s}`),
        count: holdings.bySource[s] ?? 0,
      }),
    )
    .join(t("common.listSeparator"));
  const summary = (
    <>
      {t("accounts.holdings", { count: holdings.total })}
      {breakdown && (
        <span className="ml-1 text-muted-foreground">
          {t("accounts.holdingsBreakdown", { breakdown })}
        </span>
      )}
    </>
  );
  if (holdings.total === 0) return <p className="text-sm">{summary}</p>;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer">
        {summary}
        <span className="ml-2 text-primary">{t("accounts.holdingsShow")}</span>
      </summary>
      <ul className="mt-2 grid gap-1 pl-4">
        {holdings.exams.map((e) => (
          <li key={e.setId} className="flex flex-wrap items-baseline gap-x-3">
            <span>{e.title ?? e.setId}</span>
            <span className="font-mono text-xs text-muted-foreground">{e.setId}</span>
            <span className="text-muted-foreground">
              {t(`examSet.holdingSource.${e.source}`)}
            </span>
            <span className="text-muted-foreground">
              <LocalTime value={e.acquiredAt} format="day" />
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

function AccountRow({
  listing: { account, holdings },
  action,
  isSelf,
}: {
  listing: AccountListing;
  action: Action;
  isSelf: boolean;
}) {
  const [state, formAction, isPending] = useActionState(action, {});
  const t = useTranslations();
  return (
    <li className="rounded-xl border border-border bg-surface p-4">
      <form action={formAction} className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <input type="hidden" name="accountId" value={account.id} />
        <span className="min-w-56 font-medium">
          {account.email}
          {isSelf && (
            <span className="ml-2 text-xs text-muted-foreground">
              {t("accounts.you")}
            </span>
          )}
        </span>
        <RoleCheckboxes checked={account.roles} />
        <Button type="submit" variant="secondary" size="sm" disabled={isPending}>
          {isPending ? t("common.saving") : t("common.save")}
        </Button>
        <Messages state={state} />
      </form>
      <div className="mt-2">
        <Holdings holdings={holdings} />
      </div>
    </li>
  );
}

type Props = {
  accounts: AccountListing[];
  selfId: string;
  setRoles: Action;
  addAccount: Action;
};

/**
 * 管理權限：指定每個帳號的角色、新增帳號。角色能做哪些功能是固定的，寫在程式裡。
 * 依角色分頁看（#376），每個帳號列出擁有幾份考卷。
 */
export function AccountManager({ accounts, selfId, setRoles, addAccount }: Props) {
  const [addState, addFormAction, adding] = useActionState(addAccount, {});
  const [filter, setFilter] = useState<RoleFilter>("all");
  const t = useTranslations();
  const counts = countByRoleFilter(accounts.map((l) => l.account));
  const shown = accounts.filter((l) => matchesRoleFilter(l.account.roles, filter));
  const filterName = (f: RoleFilter) =>
    f === "all" ? t("accounts.filterAll") : t(`roles.${f}`);
  return (
    <div className="grid gap-8">
      <section className="rounded-xl border border-border bg-surface p-4">
        <h2 className="mb-3 font-semibold">{t("accounts.addHeading")}</h2>
        <form
          action={addFormAction}
          className="flex flex-wrap items-center gap-x-6 gap-y-2"
        >
          <input
            name="email"
            type="email"
            required
            placeholder={t("accounts.emailPlaceholder")}
            className="min-w-56 rounded-lg border border-border px-3 py-1.5"
          />
          <RoleCheckboxes checked={[]} />
          <Button type="submit" size="sm" disabled={adding}>
            {t("accounts.add")}
          </Button>
          <Messages state={addState} />
        </form>
      </section>
      <section className="grid gap-3">
        <div
          role="group"
          aria-label={t("accounts.filterLabel")}
          className="flex flex-wrap gap-2"
        >
          {ROLE_FILTERS.map((f) => (
            <Button
              key={f}
              size="xs"
              variant={f === filter ? "primary" : "secondary"}
              aria-pressed={f === filter}
              onClick={() => setFilter(f)}
            >
              {filterName(f)} {counts[f]}
            </Button>
          ))}
        </div>
        {shown.length === 0 ? (
          <EmptyState>{t("accounts.filterEmpty")}</EmptyState>
        ) : (
          <ul className="grid gap-3">
            {shown.map((l) => (
              <AccountRow
                key={l.account.id}
                listing={l}
                action={setRoles}
                isSelf={l.account.id === selfId}
              />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
