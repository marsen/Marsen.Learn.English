# Design：對話說「some／my…＋答案」，照寫也算對（#415）

**日期**：2026-12-29　**判級**：`build`，不寫 spec
**依據**：marsen/Marsen.Backlog#415；接續 #409

## 問題

客人說 some cheese，答案只收 cheese，學生照寫會被算錯。AI 審稿會擋，補收後還要停下來等人確認。

## 做法

組 `script.json` 時，程式找出對話真的說了「前導字＋答案」的題，寫進新欄位 `lead_forms`。規則寫在 `generator/README.md`〈可接受答案的字數〉後面那段，程式在 `core/answer.py` 的 `find_lead_forms`。讀的地方都改用 `read_added`（AI 補的＋`lead_forms`）。

| 放哪裡 | 結論 |
| --- | --- |
| `script.json` 的 `lead_forms` | **採用**。跟著稿子重算；有沒有這個欄位就能分新舊題組 |
| `plan.json` | 不做。plan 一改，稿子和錄音都過期 |
| `answer_fix.json` | 不做。那裡只記 AI 補的，混進去會被當成「擋下後補過答案」 |
| 打包時才算，不存 | 不做。舊題組的答案會跟著變 |

拿不準就不補：漏補還有 AI 審稿接著，補錯沒有人擋。

## 舊題組不受影響

沒有 `lead_forms` 就跟以前一樣。358 套逐套和 main 比：驗證、指紋鏈、完整答案清單、審稿和篩選 prompt、超字數掃描，0 差異。提示檔一個字都沒改，不會過期。

## 已知限制

- 答案後面可接的字是一張小清單，沒列到的留給 AI 審稿
- 題目卷空格前是形容詞（`a new ____`）時看不出前面有冠詞，會照補
- `her` 當受詞也會收：I'll give her lunch 會收 her lunch
- 答案是形容詞、後面接逗號或 in 時看不出話沒說完：my leather, brown jacket 會收 my leather
- 否定只認緊接在前導字前面的 not／n't：It's never my car、I can't use my car 仍會收 my car
- 題目卷空格前印的是 another、each、its、one 時，仍會補
- 只處理前導字；AI 審稿仍可能因為別的寫法擋下

## 不做

補舊題組的漏收（只列清單）；改寫稿規則；改網站計分。
