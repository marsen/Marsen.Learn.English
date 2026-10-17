import hashlib
import json

from .jsonio import jn

SCHEMA_VERSION = 1
GENERATOR_VERSION = "0.1.0"


def canonical(value):
    """鍵排序的 JSON 字串，格式與 Node 版相同，雜湊才會一致。"""
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{canonical(value[k])}" for k in sorted(value)) + "}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return jn(value)
    return json.dumps(value, ensure_ascii=False)


def hash_of(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()[:16]


def make_artifact_info(topic, recipes, profile):
    return {
        "schema_version": SCHEMA_VERSION,
        "generator_version": GENERATOR_VERSION,
        "inputs": {"topic": hash_of(topic), "recipes": hash_of(recipes), "profile": hash_of(profile)},
    }


def stale_inputs(artifact, topic, recipes, profile):
    """輸入的主題檔、配方檔、設定檔只要有一個改了，舊產物就是過期的。"""
    now = make_artifact_info(topic, recipes, profile)["inputs"]
    have = ((artifact or {}).get("inputs")) or {}
    return [k for k in now if have.get(k) != now[k]]
