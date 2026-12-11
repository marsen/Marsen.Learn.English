import { notFound } from "next/navigation";
import { isLocale } from "@/domain/i18n/locale";

/**
 * 網址帶語言（#360）：每一頁都在 /<語言>/ 底下。<html>、LocaleProvider 在 root layout（src/app/layout.tsx），
 * 這裡只擋不認得的語言（proxy 已經把沒帶語言的網址導走，這裡是保險）。
 */
export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return children;
}
