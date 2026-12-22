"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { Button } from "@/presentation/components/ui/Button";

/** 複製一段文字到剪貼簿（例如老師的回饋，貼給 AI）；touch：手機上高一點好點（學生看得到的要開） */
export function CopyButton({
  text,
  label,
  touch,
}: {
  text: string;
  label: string;
  touch?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const t = useTranslations("common");

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <Button variant="secondary" size="sm" touch={touch} onClick={copy}>
      {copied ? t("copied") : label}
    </Button>
  );
}
