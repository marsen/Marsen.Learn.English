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
      <div className="text-justify text-xs leading-snug md:columns-2 md:gap-8">
        <p>{t("intro", { brand })}</p>
        {PRIVACY_SECTIONS.map(({ key, lead, note, items }, i) => (
          <Section
            key={key}
            no={i + 1}
            title={t(`sections.${key}.title`)}
            lead={lead && t(`sections.${key}.lead`)}
          >
            {items.map((item, j) => (
              <p key={item.key} className="mt-1">
                <span className="mr-1 font-semibold">
                  {i + 1}.{j + 1} {t(`sections.${key}.items.${item.key}.label`)}
                </span>
                {t(`sections.${key}.items.${item.key}.text`)}
              </p>
            ))}
            {note && <p className="mt-1">{t(`sections.${key}.note`)}</p>}
          </Section>
        ))}
        <Section no={PRIVACY_SECTIONS.length + 1} title={t("sections.contact.title")}>
          <p>{t("sections.contact.operator")}</p>
          <p className="mt-1">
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
      </div>
    </Page>
  );
}

function Section({
  no,
  title,
  lead,
  children,
}: {
  no: number;
  title: string;
  lead?: string;
  children: ReactNode;
}) {
  const t = useTranslations("privacy");
  return (
    <section className="mt-3 break-inside-avoid-column">
      <h2 className="font-bold uppercase">
        {t("article", { no })} {title}
      </h2>
      {lead && <p className="mt-1">{lead}</p>}
      {children}
    </section>
  );
}
