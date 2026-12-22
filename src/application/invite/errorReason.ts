/**
 * 寫進 log 的錯誤原因，不帶邀請碼（#354）。資料庫套件的錯誤訊息會附上查詢和參數（含碼），
 * 真正的原因在最裡層的 cause；最裡層的訊息萬一還是有碼，再換掉。
 */
export function errorReason(e: unknown, code: string): string {
  let root = e;
  while (root instanceof Error && root.cause !== undefined) root = root.cause;
  const message = root instanceof Error ? root.message : String(root);
  return message.replaceAll(code, "[code]");
}
