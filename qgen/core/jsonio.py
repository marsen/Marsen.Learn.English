"""讀寫 JSON 的共用小工具，格式與 Node 版逐字一致（縮排 2 格、不跳脫中文、檔尾換行）。"""
import json
from pathlib import Path


def _parse_float(s):
    # JavaScript 的 JSON.parse 把 1.0 當成 1，這裡一致
    f = float(s)
    return int(f) if f.is_integer() else f


def loads(text):
    return json.loads(text, parse_float=_parse_float)


def read_json(path):
    return loads(Path(path).read_text(encoding="utf-8"))


def dumps(value):
    """等同 JavaScript 的 JSON.stringify(value, null, 2)。"""
    return json.dumps(value, indent=2, ensure_ascii=False)


def write_json(path, value):
    Path(path).write_text(dumps(value) + "\n", encoding="utf-8")


def read_text(path):
    # 不做換行轉換，雜湊才會和 Node 版相同
    return Path(path).read_bytes().decode("utf-8")


def jn(x):
    """把數字轉成字串，規則同 JavaScript（15.0 → "15"）。"""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)
