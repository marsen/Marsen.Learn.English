# %% [markdown]
# # 題組產生流程
# 最上面的控制區選題組，下面一條流程、十個步驟加一個試做畫面，每步一格。**每一格都可以單獨執行**；要一次跑完，按工具列的 ▶▶（Run All）。
#
# - **做新題**：按最上面的「🎲 抽新題」（可先選主題，不選就隨機）。題組自動命名並設為目前題組，不用改任何程式。
# - **看舊題**：從最上面的下拉選單選一個，下面每一格都會對它執行。選擇存在檔案裡，重開 notebook 也記得。
# - 每一格最上面會顯示：步驟、題組、類型（程式／AI／人工）、輸入檔、輸出檔、執行前的狀態，執行中有跳動的秒數。
# - 沒做的才做，已是最新的會顯示「略過」；上游改了的會停下來說明，不會自己重做。
# - 某一步要重做：在那一格的 `step` 裡加 `force=True`。
# - AI 回覆方式（最上面選）：
#   - 自動（claude）：自動呼叫 `claude -p`（每次全新對話、看不到專案檔案），驗證沒過自動重寫最多 2 次，Run All 會一路跑到打包。
#   - 手動：停在需要 AI 的那一格，格子底下出現 prompt（可複製）與貼上框，貼上後按「套用並繼續」。
#   - 沒有安裝 `claude` 指令時只能手動。
# - 沒有人工審稿：AI 審稿（第 8 步）的結論與所有示警會隨成品帶走，由下游（web）決定要不要採用。
# - 開檔：`jupytext --to ipynb notebooks/pipeline.py` 產生 .ipynb；`.py` 是正本。

# %%
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()))   # 從 notebooks/ 或專案根目錄開都行
from src.nb import step, picker, status, show_result
picker()                         # 選題組／🎲 抽新題／AI 回覆方式

# %% [markdown]
# ## 目前進度

# %%
status()

# %% [markdown]
# ## 1. 抽籤
# 由最上面的「🎲 抽新題」完成；這一格只是流程的第一步，已抽過會顯示「略過」。

# %%
step("draw")

# %% [markdown]
# ## 2. plan（AI）— 每題的答案與陷阱

# %%
step("plan")

# %% [markdown]
# ## 3. paper — 題目卷

# %%
step("paper")

# %% [markdown]
# ## 4. script（AI）— 對話逐字稿

# %%
step("script")

# %% [markdown]
# ## 5. validate — 自動驗證
# 自動模式下沒過會附上問題清單自動重寫逐字稿，最多 2 次。

# %%
step("validate")

# %% [markdown]
# ## 6. blind（AI）— 盲答
# 要用**全新的對話**、不能看到答案（自動模式已保證）。

# %%
step("blind")

# %% [markdown]
# ## 7. compare — 盲答與標準答案比對

# %%
step("compare")

# %% [markdown]
# ## 8. ai_review（AI，選用）— 獨立 AI 審稿
# 用全新對話扮演沒看過這題的審稿人：逐條裁決程式的示警（真問題或誤報）並找其他問題；結果寫進 `review-report.md`。
# 結論（通過／有疑慮）由程式依規則判定，不採信 AI 自己說的。手動模式要明確執行這一格（`ai_review=True`）才會做；自動模式預設會做。

# %%
step("ai_review", ai_review=True)

# %% [markdown]
# ## 9. speak — 合成錄音
# 需要 Kokoro 與 ffmpeg，會跑一陣子（第一次比較久，有快取之後很快）。執行時標頭有秒數，下面會一句一句顯示「[第幾句/共幾句]」。

# %%
step("speak")

# %% [markdown]
# ## 10. bundle — 打包
# 輸出 `results/out/<題組>/set.json` 與 `audio.mp3`。沒有人工審稿：AI 審稿的結論（`ai_review.verdict`）與所有示警隨成品帶走，有疑慮的題組照樣打包，由下游決定。

# %%
step("bundle")

# %% [markdown]
# ## 11. 試做／檢查
# 題目卷、錄音播放器、答案、盲答核對、逐字稿放在同一個畫面：先聽錄音填一遍，再勾選「顯示答案」核對。只讀檔案，不改任何東西。

# %%
show_result()

