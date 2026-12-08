# 驗收紀錄：[Question.Generator] AI 審稿不報題目設計偏好

**日期**：2026-11-27
**對象**：branch `feat/292-ac4`（從 main `a3dab51` 開），commit `c2dc5c3`
**依據**：marsen/Marsen.Backlog#292 AC-4、AC-5
**判級**：`build`，不寫 spec、不寫 design
**環境**：Claude Code 2.1.332，`claude-opus-5-5`，`prompt_cache = "5m"`，訂閱方案

## 結論

- **AC-4 達成**：S1～S4 四份審稿指示都在「不評整份難易度」旁加一條（見〈改了什麼〉）
- **AC-5 達成**：重跑 `s1-tour-0002` 的 S2～S4 審稿，設計偏好類意見 **0 則**（s3 q09「沒有干擾選項、沒考到聽最後決定」消失，s3 重跑兩次都沒出現）；單題真問題照報（s3 q04 證據句問題在第二次照報）；整段的 naturalness、consistency 也照報（s2），新指示沒有讓 AI 把其他類別收掉
- 花費：4 次呼叫，估計 **$0.287**（輸入 8、快取寫 30,754、快取讀 2,596、輸出 6,647 token），共約 77 秒

## 改了什麼

`src/steps/ai_review/prompt.md`（S1）、`prompt.s2.md`、`prompt.s3.md`、`prompt.s4.md`，都接在 "Use the difficulty category only for a specific question that cannot be answered, or can be answered without listening." 那句下面，四份同一段文字：

> Do not report test-design preferences either: that a question has no distractor or no competing option, that a trap or distractor could be added, or that a question could be harder or test more listening skill. A question without a trap is fine as written. This does not narrow anything else on this list: still report every real problem, such as an answer that is not unique, an answer the transcript does not support, a question that can be answered without listening, a contradiction, a trap named in the key that does not happen in the transcript, or words that are hard to hear correctly when spoken.

- 寫在「What to check」的難易度那條（S1 第 6 條、S2／S3 第 7 條、S4 第 6 條），不動 #309（`feat/309-next`）加的「How to classify problems with the written forms of an answer」段落，日後合併不會撞同一段
- 第 3 條（S1／S4「trap 要能作用、不能太明顯」）沒改：key 寫了的陷阱沒作用仍算真問題；新的一條只排除「沒設計的東西」
- 現有題組的 AI 審稿都會標成過期（指紋變）。`tests/test_section4.py` 釘住的 S1 `ai_review` 雜湊 `237cc354e2679cf0` → `fa4111520a1b2a7c`，註解記上這次的例外

## 做法

1. 從 `.team-worktrees/qg-284/results/sets/` 複製 `s2-volunteer-0001`、`s3-study-0001`、`s4-roman-0002` 到本 worktree 的 `results/sets/`（原本的不動）。稿子不重做，比的是同一份稿子、新審稿指示
2. 照 2026-11-26 的做法：先把 `responses/ai_review.json` 改名成 `.bak.json`，再 `uv run python -m src generate ai_review results/sets/<id> --text claude --force`。沒用 `run`（會進 `_review_gate`，可能自動重寫稿子）
3. s3 是這次的目標案例，跑了兩次看是不是偶然
4. 新事件的 `prompt_hash`：s2 `1395b743940aa0b0`、s3 `7df606c25662a945`、s4 `d239f647ff434921`（11-26 是 `b37ef7da…`／`734919d1…`／`f73a3028…`，確認用的是新指示）

## 新舊比較

「舊」有兩份：11-17（`qg-284` 的 `ai_review.json`）和 11-26（上一份驗收紀錄 `acceptance-20261126.md`；那次的結果檔沒留下，以紀錄為準）。

### 設計偏好類（AC-4 要消失的）

| 題組 | 11-17 | 11-26 | 11-27（新） |
|---|---|---|---|
| s2 | q04 trap／info："one of the easier word-mapping items" | 沒有 | 沒有 |
| s3 | q09 difficulty／info："noticeably easier… little discrimination" | q09 other／info："the only matching item with no competing suggestion… nothing tests whether the candidate is listening for the final decision" | **沒有**（兩次都沒有） |
| s4 | q01 trap／info：干擾字 'century' 很弱 | 沒有 | 沒有 |

新的四份結果都沒有 "no distractor"、"no competing"、"easier"、"harder"、"discrimination" 這類說法。s3 summary 第一次寫 "F is never raised, so it works as an unused option"，第二次寫 "the unused options A and F are never adopted"：AI 有看到 q09 沒有被否決的選項，但當成正常，沒報。

### 單題真問題（AC-5 要照報的）

| 題組 | 11-26 | 11-27（新） |
|---|---|---|
| s2 | 整段 naturalness（"that's the only…" 句型像為了排除選項而寫）、q05 other | 整段 naturalness info（同一件事：每段結尾都明講排除干擾選項）、整段 consistency info（t1 "squeezing in" vs t6 "the big room"，不影響答案） |
| s3 | q04 evidence info（證據句是 Owen 的提議，不是 Linda 的同意）、q10 other info（選項 A「縮短」三次都被否決，可能靠規律排除） | 第一次 0 則；第二次 **q04 evidence info**（同一件事，照報） |
| s4 | 0 則（"No problems found"） | 0 則（"I found no problems that need fixing"） |

- s3 q04 第一次沒報、第二次報：AI 每次結果不同，不是新指示把它收掉
- s3 q10（靠規律排除選項 A，屬於「不用聽就猜得到」）兩次都沒報。這題 t27 Owen 提「cut the conclusion」、t28 Linda 說長度不是問題，A 只在 t20、t27 出現被否決，11-26 的說法是「可能」，嚴重度 info。新指示明寫「不用聽就答得出來」照報，判斷這次沒報是 AI 結果不同，不是被收掉；但只跑兩次，沒有足夠樣本證明，記下來
- s2 新的 naturalness 意見說的是稿子寫法（排除干擾的句子太刻意），不是「建議加干擾」，屬於該報的念起來不自然

| | 11-26 | 11-27 |
|---|---|---|
| finding 數（s2／s3／s4） | 2／3／0＝5 | 2／0 或 1／0＝2～3 |
| 設計偏好類 | 1（s3 q09） | 0 |
| warn 以上 | 0 | 0 |

## 花費（`qgen stats`，只算這次 4 次呼叫）

| 題組 | 輸入 | 快取寫 | 快取讀 | 輸出 | 估計費用 | 秒數 |
|---|---|---|---|---|---|---|
| s2-volunteer-0001 | 2 | 7,581 | 649 | 1,620 | $0.070 | 18.9 |
| s3-study-0001（第一次） | 2 | 7,863 | 649 | 1,759 | $0.075 | 20.5 |
| s3-study-0001（第二次） | 2 | 7,823 | 649 | 1,762 | $0.075 | 20.1 |
| s4-roman-0002 | 2 | 7,487 | 649 | 1,506 | $0.068 | 17.3 |
| 合計 | 8 | 30,754 | 2,596 | 6,647 | $0.287 | 76.8 |

三套同時跑，沒吃到彼此的快取（快取讀只有共用的 649），每次比 11-26 貴一點。

## 沒做的事

- 沒重跑 plan／script／blind／錄音；沒重組 `s1-tour-0002` 考卷、沒上傳
- S1 沒有重跑驗收（AC-5 只要求 S2～S4）；S1 指示同一段文字，指紋已更新
- 新結果只在本 worktree 的 `results/sets/`（不進 git）；`qg-284` 的原始題組沒動

## 追加：review 01 建議 1、2 改完後重跑（同日，commit `d78119c`）

### 改了什麼

依 `review-20261127-01.md` 建議 1、2，同一條分支再改一次（未合併，現有題組只過期一次）：

- 四份的 "a question that can be answered without listening" 補成 "a question that can be answered without listening (including by a pattern across the options or questions, for example the one option that is never denied)"
- S1、S4 的 "a trap named in the key that does not happen in the transcript" 補成 "…does not happen in the transcript or is trivially obvious (point 3)"
- `tests/test_section4.py` 的 S1 `ai_review` 雜湊 `fa4111520a1b2a7c` → `521b2eba8c51ba35`

S1 的完整新段落：

> Do not report test-design preferences either: that a question has no distractor or no competing option, that a trap or distractor could be added, or that a question could be harder or test more listening skill. A question without a trap is fine as written. This does not narrow anything else on this list: still report every real problem, such as an answer that is not unique, an answer the transcript does not support, a question that can be answered without listening (including by a pattern across the options or questions, for example the one option that is never denied), a contradiction, a trap named in the key that does not happen in the transcript or is trivially obvious (point 3), or words that are hard to hear correctly when spoken.

### 重跑（同前做法：`responses/ai_review.json` 改名後 `generate ai_review --text claude --force`，不用 `run`）

`prompt_hash`：s2 `98f6b7ccd6365b83`、s3 `40fcb62d19d125be`，和 `prompt_hash('ai_review', 2／3)` 一致。

| 題組 | 這次的意見 | 看的事 |
|---|---|---|
| s3-study-0001 | 0 則，summary "I found no problems that need fixing" | q10「選項 A 一再被否決、可能靠規律猜到」**沒報**。summary 寫 "the competing ideas (cutting the introduction or conclusion, a flowchart for the methodology) are explicitly rejected"：AI 看到 A 被否決，判斷是正常的干擾。設計偏好類仍 0 則 |
| s2-volunteer-0001 | 整段 naturalness info（t2、t4、t5 每段都用一句籠統的話排除干擾，"the pattern sounds slightly scripted around the question paper"）；q05 consistency info（t1 "squeezing in" 對 t6 "the big room"，q05 正好考場地） | 「挑沒被否定的選項就好」**沒有回來成為「不用聽就猜得到」**。同一個現象（11-17 報成 difficulty："a test-wise candidate can pick the one option that is not denied"）這次仍報成 naturalness，說的是聽起來刻意，沒說可以猜到。設計偏好類 0 則 |

- 補上「靠規律猜到」後，兩套都沒報出這類問題。這兩套的現象（s3 q10、s2 籠統排除句）AI 每次都看到了，但歸成「正常的干擾」或「不自然」，沒有判成可以不用聽就答。所以只跑一次，看不出新的這句有沒有用。沒有出現被收掉的跡象：s2 的同一件事每次都用某種類別報出來
- s2 naturalness 的建議是 "mention the gym briefly and deny it… instead of using a catch-all line"。這是改寫法讓句子自然，不是「建議加陷阱」，不算偏好類
- 11-17 的 s2 曾把「靠規律猜到」報成 difficulty；11-26、11-27（三次）都只報成 naturalness。記下來，量產時（#296 數據）可以對照

### 花費（`qgen stats`，這段 2 次呼叫）

| 題組 | 輸入 | 快取寫 | 快取讀 | 輸出 | 估計費用 | 秒數 |
|---|---|---|---|---|---|---|
| s2-volunteer-0001 | 2 | 7,605 | 649 | 1,668 | $0.072 | 20.9 |
| s3-study-0001 | 2 | 7,847 | 649 | 1,554 | $0.071 | 18.1 |
| 合計 | 4 | 15,452 | 1,298 | 3,222 | $0.142 | 39.0 |

本紀錄全部 6 次呼叫，合計估計 $0.429。
