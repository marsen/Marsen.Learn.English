"""讀寫 JSON 的共用小工具，格式固定（縮排 2 格、不跳脫中文、檔尾換行），指紋雜湊才會穩定。"""
import json
from pathlib import Path


def _parse_float(s):
    # 1.0 與 1 視為同一個數字（指紋雜湊不能因寫法不同而變）
    f = float(s)
    return int(f) if f.is_integer() else f


def loads(text):
    return json.loads(text, parse_float=_parse_float)


def read_json(path):
    return loads(Path(path).read_text(encoding="utf-8"))


def dumps(value):
    """固定格式的 JSON 輸出（縮排 2 格）。"""
    return json.dumps(value, indent=2, ensure_ascii=False)


def write_json(path, value):
    Path(path).write_text(dumps(value) + "\n", encoding="utf-8")


def read_text(path):
    # 不做換行轉換，雜湊才會穩定
    return Path(path).read_bytes().decode("utf-8")


def jn(x):
    """把數字轉成字串，整數值不帶小數點（15.0 → "15"）。"""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)
