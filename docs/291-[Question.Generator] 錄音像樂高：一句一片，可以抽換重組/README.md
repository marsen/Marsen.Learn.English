# #291 錄音像樂高：一句一片，可以抽換重組

spec（story）、design 在 `generator/docs/291-[Question.Generator] 錄音像樂高：一句一片，可以抽換重組/`。
工作室的設計：`designs/studio.md`。

本 repo 網站負責的部分：本機工作室：Sets 頁的「修改」→ `/admin/sets/<編號>/edit`

- story 04：兩道關卡（不是正式環境＋設了 `STUDIO_QG_RESULTS`，否則 404；只有管理員有的「工作室」功能），頁面、伺服器端動作、錄音都檢查 ✅
- story 06：審題畫面重用老師審稿頁（`ReviewForm` 唯讀模式）、逐片段播放、問題與語速 ✅
- story 09：重錄、選版、打包、重跑聽錄音作答的按鈕 ✅（鎖定不做）
- story 05：可折疊的出題進度樹（不做，Marsen 2026-12-06）
- story 10：工作室按鈕出題（暫不做，Marsen 2026-12-03）
