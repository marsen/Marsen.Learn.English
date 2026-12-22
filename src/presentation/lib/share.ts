type Sharer = { share(data: ShareData): Promise<void> };

/**
 * 開系統的分享選單（手機常見）。使用者自己關掉（AbortError）不算錯誤；其他錯誤照樣丟出去。
 */
export async function shareWith(sharer: Sharer, data: ShareData): Promise<void> {
  try {
    await sharer.share(data);
  } catch (e) {
    if (e instanceof Error && e.name === "AbortError") return;
    throw e;
  }
}
