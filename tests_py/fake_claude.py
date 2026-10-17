"""測試用的假 claude：讀標準輸入的 prompt、記到 log，從佇列拿下一個檔案的內容當回覆。
環境變數：FAKE_QUEUE（JSON 陣列，每項是檔案路徑；"GARBAGE" 代表回非 JSON；"FAIL" 代表失敗結束）、FAKE_LOG（log 檔）、FAKE_STATE（記進度）。"""
import json
import os
import sys

prompt = sys.stdin.read()
queue = json.loads(os.environ["FAKE_QUEUE"])
state = os.environ["FAKE_STATE"]
n = int(open(state).read()) if os.path.exists(state) else 0
open(state, "w").write(str(n + 1))
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "cwd_files": os.listdir("."), "prompt": prompt}) + "\n")
item = queue[min(n, len(queue) - 1)]
if item == "FAIL":
    print("boom", file=sys.stderr)
    sys.exit(7)
if item == "GARBAGE":
    print("抱歉，我無法提供 JSON。")
else:
    print("好的，以下是結果：\n```json\n" + open(item, encoding="utf-8").read() + "\n```")
