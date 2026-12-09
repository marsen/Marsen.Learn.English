/**
 * 結果卡上單選一個選項的底色：
 * - 正解（伺服器有給才知道）：綠
 * - 你選的：答對綠、答錯紅（看批改結果，路人沒有正解也一樣）
 * - 其他：不上色
 */
export function choiceOptionTone(
  mine: boolean,
  right: boolean,
  correct: boolean,
): "correct" | "wrong" | null {
  if (right) return "correct";
  if (mine) return correct ? "correct" : "wrong";
  return null;
}
