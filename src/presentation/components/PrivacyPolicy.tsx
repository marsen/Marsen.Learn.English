"use client";

import type { ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Page, PageHeader } from "@/presentation/components/ui/Page";
import {
  PRIVACY_CONTACT_EMAIL,
  PRIVACY_SECTIONS,
  PRIVACY_UPDATED,
} from "@/presentation/content/privacy";

/** 隱私權政策（#392）。文字在翻譯檔 privacy.*，結構在 presentation/content/privacy.ts */
export function PrivacyPolicy() {
  const t = useTranslations("privacy");
  const brand = useTranslations("common")("brand");

  return (
    <Page>
      <PageHeader
        title={t("title")}
        description={t("updated", { date: PRIVACY_UPDATED })}
      />
      <p>{t("intro", { brand })}</p>
      {PRIVACY_SECTIONS.map(({ key, lead, note, items }) => (
        <Section
          key={key}
          title={t(`sections.${key}.title`)}
          lead={lead && t(`sections.${key}.lead`)}
        >
          <dl className="space-y-3">
            {items.map((item) => (
              <Entry
                key={item.key}
                label={t(`sections.${key}.items.${item.key}.label`)}
                text={t(`sections.${key}.items.${item.key}.text`)}
              />
            ))}
          </dl>
          {note && <p className="mt-4">{t(`sections.${key}.note`)}</p>}
        </Section>
      ))}
      <Section title={t("sections.contact.title")}>
        <p>{t("sections.contact.operator", { brand })}</p>
        <p className="mt-2">
          {t.rich("sections.contact.email", {
            email: PRIVACY_CONTACT_EMAIL,
            mail: (chunks) => (
              <a
                href={`mailto:${PRIVACY_CONTACT_EMAIL}`}
                className="text-primary underline max-md:inline-flex max-md:min-h-11 max-md:items-center"
              >
                {chunks}
              </a>
            ),
          })}
        </p>
      </Section>
    </Page>
  );
}

function Section({
  title,
  lead,
  children,
}: {
  title: string;
  lead?: string;
  children: ReactNode;
}) {
  return (
    <section className="mt-10">
      <h2 className="mb-3 text-xl font-semibold">{title}</h2>
      {lead && <p className="mb-4">{lead}</p>}
      {children}
    </section>
  );
}

function Entry({ label, text }: { label: string; text: string }) {
  return (
    <div>
      <dt className="font-medium">{label}</dt>
      <dd className="text-muted-foreground">{text}</dd>
    </div>
  );
}
