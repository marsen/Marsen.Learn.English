# 驗收紀錄：#317 topic-usage 實地跑一次（只讀）

日期：2026-12-01　分支：`feat/317-next`（worktree `qg-317`，`content/` 和 `origin/main` 一樣，已含 #314）

## 怎麼跑的

- 程式在 `qg-317` 跑。`qg-317` 的 `content/topics/` 和 `qg-314` 的一字不差（#314 已合併進 main），所以「在 `qg-314` 跑 `memory-sleep`」用 `qg-317` 跑等價。
- Marsen 的 `Question.Generator` checkout 停在舊的 main（`a3dab51`，#314 合併之前），不能在那裡放新程式；改用 API 只讀載入它的 `content/`（`load_content(<Question.Generator>)`）跑同一個 `compare_set`，等同「在 `Question.Generator`（main）跑」，結果在第 4 節。
- 位置：Marsen 的 `Question.Generator/results`、`qg-accept`、`qg-284`、`qg-314`（給 checkout 根目錄）。
- **沒有照印出的指令重產**（M1）；沒跑 `claude -p`、錄音、上傳、雲端指令。

## 1. 只讀檢查（AC-4）

跑之前、之後把四個 results 底下每個檔案的 sha256 和修改時間（ns）記下來比對，四個 checkout 的 `git status --short` 也比對：

- 32550 個檔案：雜湊、修改時間**完全一樣**（`cmp before.txt after.txt` 沒有差異）
- `git status`：跑前跑後一樣（`qg-accept`、`qg-284` 的 `notebooks/pipeline.ipynb` 是原本就有的修改，不是這次造成的）

## 2. 總表（不給主題 id）

`uv run python -m src topic-usage ~/Repo/Marsen/Question.Generator .team-worktrees/qg-accept .team-worktrees/qg-284 .team-worktrees/qg-314`（結束碼 0）

```
比對的主題檔：/Users/marsen/Repo/Marsen/.team-worktrees/qg-317/content/topics
位置：/Users/marsen/Repo/Marsen/Question.Generator/results、/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results、/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results、/Users/marsen/Repo/Marsen/.team-worktrees/qg-314/results

主題                        Section  題組  不一致  沒快照  考卷
airport-customs             1        2     2       0       0
bike-hire                   1        2     1       0       0
car-rental                  1        5     2       1       2
clinic-registration         1        2     1       0       0
course-enrolment            1        2     2       0       0
delivery-service            1        2     2       0       0
flat-rental                 1        2     1       0       0
gym-membership              1        3     0       1       0
hotel-booking               1        2     0       0       0
job-agency                  1        2     0       0       0
library-card                1        3     2       1       0
lost-property               1        2     1       0       0
restaurant-booking          1        2     2       0       0
tour-booking                1        3     0       0       2
arts-festival               2        0     0       0       0
bus-network                 2        0     0       0       0
campus-welcome              2        0     0       0       0
charity-run                 2        0     0       0       0
farm-park                   2        0     0       0       0
museum-tour                 2        0     0       0       0
nature-reserve              2        0     0       0       0
outdoor-centre              2        0     0       0       0
recycling-centre            2        0     0       0       0
sports-centre               2        0     0       0       0
staff-induction             2        0     0       0       0
theatre-tour                2        0     0       0       0
town-redevelopment          2        0     0       0       0
volunteer-programme         2        4     4       0       3
app-usability               3        0     0       0       0
children-reading            3        0     0       0       0
dissertation-choice         3        0     0       0       0
field-trip                  3        0     0       0       0
food-waste-survey           3        0     0       0       0
language-learning           3        0     0       0       0
literature-review           3        0     0       0       0
marketing-case-study        3        0     0       0       0
oral-history                3        0     0       0       0
packaging-design            3        0     0       0       0
plant-growth                3        0     0       0       0
study-spaces-project        3        3     1       0       4
tourism-impact              3        0     0       0       0
work-placement              3        0     0       0       0
bee-pollination             4        1     0       0       0
clock-history               4        1     0       0       0
consumer-choice             4        1     0       0       0
coral-reefs                 4        2     1       0       1
gut-bacteria                4        1     0       0       0
infant-language             4        1     0       0       0
lighthouse-history          4        1     0       0       0
memory-sleep                4        2     1       0       1
ocean-energy                4        1     0       0       0
octopus-intelligence        4        1     0       0       0
roman-concrete              4        2     1       0       2
space-debris                4        1     0       0       0
urban-heat                  4        1     0       0       0
volcano-hazards             4        1     0       0       0
```

## 3. 單一主題

### `volunteer-programme`（Marsen 的 results、`qg-accept`、`qg-284`）

```
主題 volunteer-programme（Section 2「社區中心志工活動說明」）
比對的主題檔：/Users/marsen/Repo/Marsen/.team-worktrees/qg-317/content/topics/volunteer-programme.json

/Users/marsen/Repo/Marsen/Question.Generator/results
  題組：沒有
  完整考卷：沒有

/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
  題組（3 套，3 套不一致）
    s2-volunteer-0001  情境 welcome-evening  抽題 2026-11-25  進度 voiced  不單獨打包（單選、配對）
      不一致，要重新選角、從 plan 重出
      主題寫 GB，這套的 Host 是 en-US
      plan、稿子看到的內容變了
      相關欄位：variants[welcome-evening].setting（改了）、country（新增）、host（新增）
      不影響這套：variants[open-day].setting（改了）
    s2-volunteer-0002  情境 open-day  抽題 2026-11-25  進度 papered  不單獨打包（單選、配對）
      不一致，從 plan 重出
      plan、稿子看到的內容變了
      相關欄位：variants[open-day].setting（改了）
      不影響這套：variants[welcome-evening].setting（改了）
    s2-volunteer-0003  情境 welcome-evening  抽題 2026-11-25  進度 voiced  不單獨打包（單選、配對）
      不一致，從 plan 重出
      plan、稿子看到的內容變了
      相關欄位：variants[welcome-evening].setting（改了）
      不影響這套：variants[open-day].setting（改了）
  完整考卷（2 份，2 份要重組）
    s1-car-0002  4 段  已合成 2026-11-25  /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/out/exams/s1-car-0002/set.json
      S2 s2-volunteer-0001 不一致（S1、S3、S4 是別的主題，不在這次比對）
    s1-car-0003  4 段  已合成 2026-11-25  /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/out/exams/s1-car-0003/set.json
      S2 s2-volunteer-0003 不一致（S1、S3、S4 是別的主題，不在這次比對）

/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
  題組（1 套，1 套不一致）
    s2-volunteer-0001  情境 open-day  抽題 2026-11-17  進度 drawn  不單獨打包（單選、配對）
      不一致，要重新選角、從 plan 重出
      主題寫 GB，這套的 Host 是 en-US
      plan、稿子看到的內容變了
      相關欄位：variants[open-day].setting（改了）、country（新增）、host（新增）
      不影響這套：variants[welcome-evening].setting（改了）
  完整考卷（1 份，1 份要重組）
    s1-tour-0002  4 段  已合成 2026-11-17  /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/out/exams/s1-tour-0002/set.json
      S2 s2-volunteer-0001 不一致（S1、S3、S4 是別的主題，不在這次比對）

重產指令（在 /Users/marsen/Repo/Marsen/.team-worktrees/qg-317 執行）
  /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
    # s2-volunteer-0001：要重新選角、從 plan 重出
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src snapshot /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0001 --refresh-topic
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src cast /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0001 --recast
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src accept /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0001 skeleton --note '主題 volunteer-programme 改過，同步快照（topic-usage）'
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src run /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0001 --from plan --force --text claude
    # s2-volunteer-0002：從 plan 重出
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src snapshot /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0002 --refresh-topic
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src accept /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0002 skeleton --note '主題 volunteer-programme 改過，同步快照（topic-usage）'
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src run /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0002 --from plan --force --text claude
    # s2-volunteer-0003：從 plan 重出
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src snapshot /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0003 --refresh-topic
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src accept /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0003 skeleton --note '主題 volunteer-programme 改過，同步快照（topic-usage）'
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src run /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0003 --from plan --force --text claude
    # 考卷 s1-car-0002：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s1-car-0002 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0001 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s3-study-0001 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s4-coral-0001 --id s1-car-0002
    # 網站上的考卷覆蓋上傳後會回到待審
    # 考卷 s1-car-0003：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s1-car-0003 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0003 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s3-study-0002 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s4-memory-0001 --id s1-car-0003
    # 網站上的考卷覆蓋上傳後會回到待審
  /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
    # s2-volunteer-0001：要重新選角、從 plan 重出
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src snapshot /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 --refresh-topic
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src cast /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 --recast
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src accept /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 skeleton --note '主題 volunteer-programme 改過，同步快照（topic-usage）'
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src run /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 --from plan --force --text claude
    # 考卷 s1-tour-0002：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s1-tour-0002 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s3-study-0001 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s4-roman-0002 --id s1-tour-0002
    # 原本的標題是另外給的（IELTS Listening Test (Sections 1, 2, 3, 4)），要沿用就自己補 --title
    # 網站上的考卷覆蓋上傳後會回到待審
```

### `memory-sleep`（`qg-accept`、`qg-284`、`qg-314`）

```
主題 memory-sleep（Section 4「睡眠與記憶」）
比對的主題檔：/Users/marsen/Repo/Marsen/.team-worktrees/qg-317/content/topics/memory-sleep.json

/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
  題組（1 套，1 套不一致）
    s4-memory-0001  情境 public  抽題 2026-11-25  進度 voiced  已打包 2026-11-25
      情境已刪，要重抽一套新的
      情境 public 已經不在主題檔（目前的情境：undergraduate、ageing）
      相關欄位：variants[public]（刪除）、fields_pool[old_view].only_variants（新增）、fields_pool[deep_sleep_memory].only_variants（新增）、fields_pool[dream_sleep_learning].only_variants（新增）、fields_pool[study_task].only_variants（新增）、fields_pool[rest_type].only_variants（新增）、fields_pool[gain_link].only_variants（新增）、fields_pool[bedroom_problem].only_variants（新增）、fields_pool[bedtime_revision].only_variants（新增）、fields_pool[regular_thing].only_variants（新增）、fields_pool[next_group].only_variants（新增）
      不影響這套：form.rows[baby_reason]（新增）、form.rows[teen_cause]（新增）、form.rows[daytime_rest]（新增）、form.rows[older_strength]（新增）、form.rows[declining_memory]（新增）、form.rows[linked_problem]（新增）、form.rows[study_length]（新增）、form.rows[worn_place]（新增）、form.rows[declining_test]（新增）、form.rows[outdoor_help]（新增）、form.rows[afternoon_activity]（新增）、form.rows[care_change]（新增）、form.section_styles.Sleep across the lifespan（新增）、form.section_styles.Memory in later life（新增）、form.section_styles.A long-term study（新增）、form.section_styles.Helping older adults（新增）、variants[undergraduate].setting（改了）、variants[undergraduate].announce（新增）、variants[ageing]（新增）、fields_pool[classic_material].only_variants（新增）、fields_pool[replay_feature].only_variants（新增）、fields_pool[evening_avoid].only_variants（新增）、fields_pool[baby_reason]（新增）、fields_pool[teen_cause]（新增）、fields_pool[daytime_rest]（新增）、fields_pool[older_strength]（新增）、fields_pool[declining_memory]（新增）、fields_pool[linked_problem]（新增）、fields_pool[study_length]（新增）、fields_pool[worn_place]（新增）、fields_pool[declining_test]（新增）、fields_pool[outdoor_help]（新增）、fields_pool[afternoon_activity]（新增）、fields_pool[care_change]（新增）
  完整考卷（1 份，1 份要重組）
    s1-car-0003  4 段  已合成 2026-11-25  /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/out/exams/s1-car-0003/set.json
      S4 s4-memory-0001 情境已刪（S1、S2、S3 是別的主題，不在這次比對）

/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
  題組：沒有
  完整考卷：沒有

/Users/marsen/Repo/Marsen/.team-worktrees/qg-314/results
  題組（1 套）
    s4-memory-0001  情境 ageing  抽題 2026-11-30  進度 ai_reviewed  沒打包
      一致
  完整考卷：沒有

重產指令（在 /Users/marsen/Repo/Marsen/.team-worktrees/qg-317 執行）
  /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
    # s4-memory-0001：骨架不合，要重抽一套新的
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src run --new --section 4 --topic memory-sleep --variant '<從 undergraduate、ageing 選一個>' --seed 346439870 --text claude
    # 考卷 s1-car-0003：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s1-car-0003 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s2-volunteer-0003 /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results/sets/s3-study-0002 <新的 S4 題組>
    # 重抽的段落是新題組，考卷編號會變；網站上的舊考卷要另外下架（#316）
    # 網站上的考卷覆蓋上傳後會回到待審
```

### `roman-concrete`（`qg-284`）

```
主題 roman-concrete（Section 4「古羅馬混凝土」）
比對的主題檔：/Users/marsen/Repo/Marsen/.team-worktrees/qg-317/content/topics/roman-concrete.json

/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
  題組（1 套，1 套不一致）
    s4-roman-0002  情境 public  抽題 2026-11-16  進度 planned  已打包 2026-11-17，成品比題組舊，要重新打包
      情境已刪，要重抽一套新的
      情境 public 已經不在主題檔（目前的情境：undergraduate、building-site）
      相關欄位：title（改了）、about（改了）、variants[public]（刪除）、fields_pool[modern_lifetime].only_variants（新增）、fields_pool[volcanic_ingredient].only_variants（新增）、fields_pool[mixing_liquid].only_variants（新增）、fields_pool[lump_belief].only_variants（新增）、fields_pool[repair_product].only_variants（新增）、fields_pool[sea_strength].only_variants（新增）、fields_pool[sample_tool].only_variants（新增）、fields_pool[repair_time].only_variants（新增）、fields_pool[cement_need].only_variants（新增）、fields_pool[disadvantage].only_variants（新增）、country（新增）、host（新增）
      不影響這套：form.rows[carried_by]（新增）、form.rows[lime_source]（新增）、form.rows[water_supply]（新增）、form.rows[frame_material]（新增）、form.rows[trapped_material]（新增）、form.rows[facing_material]（新增）、form.rows[dome_top]（新增）、form.rows[hollow_saving]（新增）、form.rows[temporary_support]（新增）、form.rows[main_threat]（新增）、form.rows[repair_match]（新增）、form.rows[visitor_damage]（新增）、form.section_styles.Materials and transport（新增）、form.section_styles.On the building site（新增）、form.section_styles.Domes and vaults（新增）、form.section_styles.Conservation today（新增）、variants[undergraduate].setting（改了）、variants[undergraduate].announce（新增）、variants[building-site]（新增）、fields_pool[main_use].only_variants（新增）、fields_pool[filler].only_variants（新增）、fields_pool[first_use].only_variants（新增）、fields_pool[carried_by]（新增）、fields_pool[lime_source]（新增）、fields_pool[water_supply]（新增）、fields_pool[frame_material]（新增）、fields_pool[trapped_material]（新增）、fields_pool[facing_material]（新增）、fields_pool[dome_top]（新增）、fields_pool[hollow_saving]（新增）、fields_pool[temporary_support]（新增）、fields_pool[main_threat]（新增）、fields_pool[repair_match]（新增）、fields_pool[visitor_damage]（新增）
  完整考卷（2 份，2 份要重組）
    exam-284-s134  3 段  已合成 2026-11-17  /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/out/exams/exam-284-s134/set.json
      S4 s4-roman-0002 情境已刪（S1、S3 是別的主題，不在這次比對）
      有段落的題組比成品新，要重組
    s1-tour-0002  4 段  已合成 2026-11-17  /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/out/exams/s1-tour-0002/set.json
      S4 s4-roman-0002 情境已刪（S1、S2、S3 是別的主題，不在這次比對）

重產指令（在 /Users/marsen/Repo/Marsen/.team-worktrees/qg-317 執行）
  /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
    # s4-roman-0002：骨架不合，要重抽一套新的
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src run --new --section 4 --topic roman-concrete --variant '<從 undergraduate、building-site 選一個>' --seed 1692477833 --text claude
    # 考卷 exam-284-s134：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s1-tour-0002 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s3-study-0001 <新的 S4 題組>
    # 重抽的段落是新題組，考卷編號會變；網站上的舊考卷要另外下架（#316）
    # 原本的標題是另外給的（IELTS Listening Test (Sections 1, 3, 4)），要沿用就自己補 --title
    # 網站上的考卷覆蓋上傳後會回到待審
    # 考卷 s1-tour-0002：題組都重產完，再重組完整考卷
    QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results uv run python -m src exam /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s1-tour-0002 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s2-volunteer-0001 /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results/sets/s3-study-0001 <新的 S4 題組>
    # 重抽的段落是新題組，考卷編號會變；網站上的舊考卷要另外下架（#316）
    # 原本的標題是另外給的（IELTS Listening Test (Sections 1, 2, 3, 4)），要沿用就自己補 --title
    # 網站上的考卷覆蓋上傳後會回到待審
```

## 4. 用 Marsen 的 `Question.Generator`（舊 main）的主題檔比

```
== /Users/marsen/Repo/Marsen/Question.Generator/results
  s1-bike-0001         inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-bike-0002         unaffected                
  s1-car-0001          inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-car-0002          no_snapshot               舊題組沒有快照，跟著題庫走；主題指紋和目前主題檔不同，用 status 看哪些步驟過期
  s1-car-0003          unaffected                
  s1-clinic-0001       unaffected                
  s1-clinic-0002       inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-course-0001       inconsistent    skeleton  欄位 phone 不允許陷阱 similar_numbers
  s1-course-0002       inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-customs-0001      inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-customs-0002      inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-delivery-0001     inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-delivery-0002     inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-flat-0001         unaffected                
  s1-flat-0002         inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-gym-0001          unaffected                
  s1-gym-0002          unaffected                
  s1-hotel-0001        unaffected                
  s1-hotel-0002        unaffected                
  s1-job-0001          unaffected                
  s1-job-0002          unaffected                
  s1-library-0001      inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-library-0002      inconsistent    skeleton  欄位 phone 不允許陷阱 similar_numbers | 主題寫 GB，這套的 Host 是 en-US
  s1-library-0003      no_snapshot               舊題組沒有快照，跟著題庫走；主題指紋和目前主題檔不同，用 status 看哪些步驟過期
  s1-lost-0001         inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-lost-0002         unaffected                
  s1-nb-0001           no_snapshot               舊題組沒有快照，跟著題庫走；主題指紋和目前主題檔不同，用 status 看哪些步驟過期
  s1-restaurant-0001   inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-restaurant-0002   inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-tour-0001         unaffected                
  s1-tour-0002         unaffected                
   {'inconsistent': 15, 'unaffected': 13, 'no_snapshot': 3}
== /Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
  s1-car-0002          inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s1-car-0003          same                      
  s2-volunteer-0001    inconsistent    cast      主題寫 GB，這套的 Host 是 en-US | plan、稿子看到的內容變了
  s2-volunteer-0002    inconsistent    plan      plan、稿子看到的內容變了
  s2-volunteer-0003    inconsistent    plan      plan、稿子看到的內容變了
  s3-study-0001        inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s3-study-0002        same                      
  s4-coral-0001        inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
  s4-memory-0001       same                      
   {'inconsistent': 6, 'same': 3}
== /Users/marsen/Repo/Marsen/.team-worktrees/qg-284/results
  s1-tour-0002         unaffected                
  s2-volunteer-0001    inconsistent    cast      主題寫 GB，這套的 Host 是 en-US | plan、稿子看到的內容變了
  s3-study-0001        unaffected                
  s4-roman-0002        inconsistent    cast      主題寫 GB，這套的 Host 是 en-US
   {'unaffected': 2, 'inconsistent': 2}
```

## 5. 和 design「現況」第 3 點的雛型對照

| 雛型（2026-11-27） | 這次 | 對得上 |
|---|---|---|
| `Question.Generator/results` S1 28 套有快照：11 套沒影響、17 套不一致 | 13 套沒影響、15 套不一致（另 3 套沒快照：`s1-car-0002`、`s1-library-0003`、`s1-nb-0001`） | 是，差的 2 套見下 |
| 其中 14 套 Host 美國口音、主題寫 GB | 14 套「主題寫 GB，這套的 Host 是 en-US」（要重新選角） | 是 |
| 2 套 `phone` 用了 `similar_numbers`（`s1-course-0001`、`s1-library-0002`） | 同這 2 套，判成骨架不合（要重抽） | 是 |
| 5 套時間欄位多了 `max_value`（待確認） | 同 5 套（`s1-clinic-0001`、`s1-delivery-0002`、`s1-lost-0001`、`s1-lost-0002`、`s1-restaurant-0001`），答案 4、7、7、4、6 都在 1–12 內，照 D14 判成沒影響。其中 `s1-clinic-0001`、`s1-lost-0002` 只差這一項，所以 17 → 15 | 是（R1 預期「大多是沒影響」） |
| plan、稿子、題目卷的輸入全都沒變 | S1 沒有一套是 plan／題目卷／稿子變了 | 是 |
| `qg-accept` `s2-volunteer-0001～0003` plan、稿子的輸入變了（setting，#301） | 三套都是「plan、稿子看到的內容變了」；`0002` 抽到 `open-day`，`welcome-evening` 改的列在「不影響這套」 | 是 |
| `qg-accept` `s1-car-0002`、`s2-volunteer-0001`、`s3-study-0001`、`s4-coral-0001` Host 美國口音 | 舊 main：四套都是「主題寫 GB，這套的 Host 是 en-US」 | 是 |
| 換成 `feat/314-next` 的主題檔：`s4-memory-0001`、`qg-284` 的 `s4-roman-0002` 情境 `public` 已刪 | 目前 main（已含 #314）：兩套都是「情境已刪」，列出目前的情境，印 `run --new … --variant '<從 … 選一個>' --seed <原本的種子>` | 是 |
| `qg-accept` 的 `s1-car-0003` 考卷有一段情境已刪 | `memory-sleep`：`s1-car-0003` 考卷 S4 情境已刪、要重組，exam 指令 S4 換成 `<新的 S4 題組>`、不帶 `--id`，提醒編號會變 | 是 |
| `qg-284` 的 `s1-tour-0002` 考卷用了 `s2-volunteer-0001`（setting 改過） | `volunteer-programme`：`qg-284` 的 `s1-tour-0002` 考卷 S2 不一致、要重組，帶 `--id s1-tour-0002` | 是 |

雛型沒列、這次多看到的：

- 舊 main 的主題檔下，`qg-284` 的 `s4-roman-0002` 也是 Host 美國口音（雛型那一列只列 `qg-accept`）。
- 目前 main（含 #314）下，`qg-accept` 的 `s4-coral-0001` 除了 Host 口音，plan、題目卷、稿子、播報也變了（#314 改寫了 `coral-reefs`）。
- `qg-284` 的 `exam-284-s134` 考卷有段落比成品新（`s4-roman-0002` 在合成之後還有步驟），標「要重組」；這份考卷的標題是當時另外給的，指令提醒自己補 `--title`。

## 結論

AC-1（列出題組、考卷、情境、日期、打包狀態）、AC-2（標出不一致、欄位、重產指令）、AC-3 的「情境已刪」在真資料上都對得上雛型；「來源已刪」（主題檔整個沒有）真資料沒有案例，由 `tests/test_topic_usage.py`（`gone-topic`）涵蓋。AC-4 只讀驗證通過。
