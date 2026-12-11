import { revalidatePath } from "next/cache";
import { LOCALES } from "@/domain/i18n/locale";
import { withLocale } from "@/domain/i18n/localePath";

/** 網址帶語言（#360）：同一頁每種語言各是一個網址，revalidatePath 要每種語言各呼叫一次 */
export function revalidateLocalized(path: string): void {
  for (const locale of LOCALES) revalidatePath(withLocale(path, locale));
}
