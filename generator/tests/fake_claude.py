"""測試用的假 claude：讀標準輸入的 prompt、記到 log，從佇列拿下一個檔案的內容當回覆。
環境變數：FAKE_QUEUE（JSON 陣列，每項是檔案路徑；"GARBAGE" 代表回非 JSON；"FAIL" 代表失敗結束；"ISERROR" 代表 is_error；
"BROKEN" 代表 --output-format json 的外層就壞掉）、FAKE_LOG（log 檔）、FAKE_STATE（記進度）。
加了 --output-format json 就照真的 claude 包成一個 JSON（result 是回覆文字，附用量）；--version 只印版本，不記 log。
log 也記快取相關的環境變數（名稱含 PROMPT_CACH），用量的 cache_creation 跟著它分 5 分鐘／1 小時（沒設照訂閱方案，1 小時）。
只認得出題工具會用的參數（跟真的 claude 一樣，參數打錯就失敗結束），--tools ""、--setting-sources "" 這種空字串值也要收。"""
import json
import os
import sys

if sys.argv[1:] == ["--version"]:
    print("9.9.9 (Fake Claude)")
    sys.exit(0)
WITH_VALUE = {"--output-format", "--model", "--tools", "--setting-sources", "--system-prompt", "--effort"}
FLAGS = {"-p", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"}
argv = sys.argv[1:]
i = 0
while i < len(argv):
    if argv[i] in WITH_VALUE and i + 1 < len(argv):
        i += 2
    elif argv[i] in FLAGS:
        i += 1
    else:
        print(f"error: unknown option '{argv[i]}'", file=sys.stderr)
        sys.exit(2)
as_json = "--output-format" in sys.argv and sys.argv[sys.argv.index("--output-format") + 1] == "json"
prompt = sys.stdin.read()
queue = json.loads(os.environ["FAKE_QUEUE"])
state = os.environ["FAKE_STATE"]
n = int(open(state).read()) if os.path.exists(state) else 0
open(state, "w").write(str(n + 1))
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "env": {k: v for k, v in os.environ.items() if "PROMPT_CACH" in k}, "cwd": os.getcwd(), "cwd_files": os.listdir("."), "prompt": prompt}) + "\n")
item = queue[min(n, len(queue) - 1)]
ttl = "5m" if os.environ.get("FORCE_PROMPT_CACHING_5M") or os.environ.get("CLAUDE_CODE_PROMPT_CACHE_TTL") == "5m" else "1h"
USAGE = {"input_tokens": 3, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 2000, "output_tokens": 50,
         "cache_creation": {"ephemeral_5m_input_tokens": 1000 if ttl == "5m" else 0, "ephemeral_1h_input_tokens": 1000 if ttl == "1h" else 0}}


def reply(text, is_error=False):
    if not as_json:
        print(text)
        return
    print(json.dumps({"type": "result", "subtype": "error_during_execution" if is_error else "success", "is_error": is_error, "result": text,
                      "duration_ms": 2500, "duration_api_ms": 2000 + n, "num_turns": 1, "total_cost_usd": 0.01 * (n + 1), "usage": USAGE,
                      "modelUsage": {"claude-fake-1": {"costUSD": 0.01 * (n + 1)}}}))


if item == "FAIL":
    print("boom", file=sys.stderr)
    sys.exit(7)
if item == "BROKEN":
    print("not json at all")
elif item == "ISERROR":
    reply("出錯了", is_error=True)
elif item == "GARBAGE":
    reply("抱歉，我無法提供 JSON。")
else:
    reply("好的，以下是結果：\n```json\n" + open(item, encoding="utf-8").read() + "\n```")
