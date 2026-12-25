"""入口：只做「指令名稱 → 步驟或指令」的分派，不放任何步驟的邏輯。
步驟在 src/steps/（順序見 steps/__init__.py）；維護與 AI 操作指令在 src/commands.py。"""
import sys

from .commands import accept, assemble, cast, revoice, doctor, generate, preview, prompt, report, snapshot, stamp_cmd, stats, status
from .content import load_content
from .exam import exam
from .listen import listen_cmd
from .move_slices import move_slices
from .notes_compare import notes_compare
from .orchestrator import run
from .over_limit import over_limit
from .recheck import recheck
from .runner import run_step
from .studio import studio
from .role_voice import audition
from .takes import pick, retake, slices
from .topic_remove import topic_remove
from .topic_usage import topic_usage
from .steps import step_by_name

# 指令名稱 → 步驟（注意：指令 blind 是「盲答比對」；叫 AI 做盲答用 generate blind／prompt blind）
COMMANDS = {
    "draw": step_by_name("draw"),
    "paper": step_by_name("paper"),
    "validate": step_by_name("validate"),
    "blind": step_by_name("blind-compare"),
    "speak": step_by_name("speak"),
    "bundle": step_by_name("bundle"),
    "run": run,
    "exam": exam,
    "listen": listen_cmd,
    "prompt": prompt, "assemble": assemble, "generate": generate, "preview": preview, "status": status, "accept": accept, "cast": cast, "revoice": revoice, "stamp": stamp_cmd, "stats": stats, "doctor": doctor, "snapshot": snapshot, "report": report,
    "topic-usage": topic_usage,
    "topic-remove": topic_remove,
    "over-limit": over_limit,
    "notes-compare": notes_compare,
    "slices": slices, "retake": retake, "pick": pick, "audition": audition,
    "recheck": recheck, "recheck-pace": recheck,          # recheck-pace 是 #329 的舊名
    "studio": studio,
    "move-slices": move_slices,
}

USAGE = """用法：
  python -m src run <set 資料夾> [--from 步驟] [--until 步驟] [--dry-run] [--force]   照順序跑一段流程（沒做的才做）
  python -m src run --new --section 4 --text claude   抽一套 Section 4（學術演講）、自動取名，一路跑到打包；不加 --section 就是 Section 1
  python -m src draw --seed 42 [--topic library-card] [--variant student] [--section 4] [--out results/sets/<id>]
  python -m src paper <set 資料夾>
  python -m src preview <set 資料夾> [--open]   產生 preview.html（題目卷、答案、逐字稿，有錄音就有播放器）；--open 直接用瀏覽器打開
  python -m src prompt plan|script|blind <set 資料夾>   印出給 AI 的 prompt
  python -m src assemble plan|script|check|ai_review|review_filter <set 資料夾> <AI 回覆.json>
  python -m src generate plan|script|blind|ai_review|review_filter <set 資料夾> [--text manual]   透過文字提供者跑一步
  python -m src speak <set 資料夾> [--speech mixed|kokoro] [--pause 20]   產生 audio/full.mp3 與 timing.json
  python -m src bundle <set 資料夾> [--out <資料夾>]   輸出 set.json + audio.mp3
  python -m src slices <set 資料夾> [<片段編號>] [--play 第幾版]   列出錄音的每一片（一句一片）；給片段編號列它的所有版本（只讀）
  python -m src retake <set 資料夾> <片段編號> [--allow-resynth]   只重錄那一片（換種子、多一版並選它），再組回整段
  python -m src pick <set 資料夾> <片段編號> <第幾版> [--allow-resynth]   選定某一版（其他版不刪），再組回整段
  python -m src recheck [<題組或完整考卷>…] [--dry-run]   照現在的錄音檢查規則重新判（#329 語速上限、#331 英美拼法、#340 引號、#356 OK／Okay、#348 語速上限 310、alright、百分比、年代、號碼、email、同音字、語氣詞）：清掉舊規則判的「沒過」；錄音不動、不呼叫 AI；不給就是 results/sets 全部（舊名 recheck-pace）
  python -m src move-slices [--dry-run] [--clean]   #330：錄音片段從共用池搬進各題組資料夾（旁白搬進 announce_cache），驗證錄音不變；--clean 驗證全過才刪舊池子
  python -m src studio <題組或考卷編號>     給網站「修改」頁（/admin/sets/<編號>/edit）讀的 JSON：草稿、片段、錄音檢查、聽錄音作答、打包狀態（只讀）
  python -m src exam <題組資料夾> [<題組資料夾>…] [--id 考卷編號 | --new-id] [--open]   把幾個 section 的題組合成一份完整考卷（格式 3.0）；--open 打開預覽頁；--new-id：網站說編號已被刪除的題組用過（setIdTaken）時另給新編號
  python -m src listen <題組或完整考卷資料夾> [--text claude|manual] [--asr-only] [--force]   聽錄音作答：Whisper 把錄音轉回文字，AI 只聽這個作答，列出念錯、聽不清楚的地方
  python -m src blind <set 資料夾>   盲答與標準答案比對
  python -m src validate <set 資料夾>
  python -m src status <set 資料夾>   看整條指紋鏈哪裡過期
  python -m src accept <set 資料夾> skeleton|plan|script|ai_review --note "改了什麼"   手動改檔後重新認可；ai_review 是放行 AI 審稿擋下的題組（連同曾被擋、還沒確認的意見）
  python -m src revoice <set 資料夾>          只換錄音聲音（角色不變、對話不用重寫），寫 voice.json，再重跑 speak
  python -m src revoice <題組或完整考卷>… --no-kokoro [--as-exam] [--dry-run]   #373：用 Kokoro 的角色換成同口音、性別、年齡的 Breeze／higgs，只重錄那些片段；--dry-run 只列出
  python -m src revoice <題組> --role <A|B> [--to <聲音>] [--dry-run]   #327：只換一個角色，人挑聲音；不給 --to 列出能換的聲音；換回錄過的聲音不重念
  python -m src audition <題組> <A|B> <聲音>   #327：用那個聲音念這個角色的一句（拼字的角色加一段拼字）試聽，存 audio/auditions/<聲音>.npy
  python -m src cast <set 資料夾> [--recast]   給舊題組補選角，--recast 照目前聲音名單重抽；完要 accept skeleton 再從 plan 重跑
  python -m src report <set 資料夾>     產出審稿報告 review-report.md（程式示警＋AI 審稿結果）
  python -m src snapshot <set 資料夾> [--refresh-topic]   給舊題組補內容快照（之後改題庫不影響它）；--refresh-topic 把快照的主題換成目前主題檔（配方、設定不動），接著要 accept skeleton
  python -m src topic-usage [<主題 id>] [<results 資料夾>…] [--json]   反查主題被哪些題組、完整考卷用到，主題檔改過後標出不一致、印重產指令（只讀）；不給 id 是每個主題一行的總表
  python -m src topic-remove <主題 id> [--dry-run]   刪主題：刪主題檔、分配表用到它的格子改 null（待補）、apart 裡有它的刪掉；已產出的題組、考卷不受影響；--dry-run 只印不改
  python -m src over-limit [<資料夾>…] [--json]   列出已做好的題組、完整考卷裡超過字數上限的可接受答案（成品 set.json 與工作資料夾都掃，只讀）
  python -m src notes-compare <set 資料夾>… [--with <sets 資料夾>]   和同情境的其他套逐題對照（新句＋答案、舊句＋答案、答案相同幾題、字面重疊幾題），只讀
  python -m src doctor   檢查這台機器的環境（ffmpeg、Kokoro、claude 指令…）
  python -m src stats [sets 資料夾]   統計：重寫率、盲答警示率、各步耗時
  python -m src stats <題組資料夾|完整考卷資料夾> [--csv]   出題花了多少 token：每一步、每一段、合計；--csv 一行一次呼叫
  python -m src stamp <set 資料夾> [--model 名稱]   給舊題組補 meta.json"""


def parse_args(argv):
    """把參數分成位置參數與旗標：--名稱 值　或單獨的 --名稱（布林）。"""
    args, flags = [], {}
    i = 0
    while i < len(argv):
        t = argv[i]
        if not t.startswith("--"):
            args.append(t)
            i += 1
            continue
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if nxt is not None and not nxt.startswith("--"):
            flags[t[2:]] = nxt
            i += 2
        else:
            flags[t[2:]] = True
            i += 1
    return args, flags


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    command, rest = (argv[0], argv[1:]) if argv else (None, [])
    step = COMMANDS.get(command)
    if not step:
        print(USAGE)
        return 0
    args, flags = parse_args(rest)
    return run_step(step, {"args": args, "flags": flags, "content": load_content()})
