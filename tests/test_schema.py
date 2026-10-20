"""set.json 的契約：schema/set.schema.json 是給網站那端的規格，打包出來的東西必須符合它。"""
import json

import jsonschema
import pytest

from src.steps.bundle import prepare_bundle

from .test_run import ROOT, stamped_fixture

SCHEMA = json.loads((ROOT / "schema" / "set.schema.json").read_text(encoding="utf-8"))
V = jsonschema.Draft202012Validator(SCHEMA)


def bundle_of(tmp_path):
    from src.content import load_content
    d = stamped_fixture(tmp_path)
    prep = prepare_bundle(d, load_content())
    assert prep["ok"], prep["problems"]
    return prep["set_json"]


def test_schema_itself_is_valid():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_real_bundle_matches_the_schema(tmp_path):
    assert list(V.iter_errors(bundle_of(tmp_path))) == []


def test_schema_version_matches_the_code():
    from src.steps.bundle import BUNDLE_SCHEMA_VERSION
    assert SCHEMA["properties"]["schema_version"]["const"] == BUNDLE_SCHEMA_VERSION


@pytest.mark.parametrize("mutate,why", [
    (lambda s: s.pop("audio"), "缺 audio"),
    (lambda s: s["audio"].update(sha256="xyz"), "雜湊格式不對"),
    (lambda s: s["answers"]["answers"][0].update(answer_policy="fuzzy"), "未知的比對規則"),
    (lambda s: s["timing"]["events"][0].update(type="music"), "未知的事件類型"),
    (lambda s: s["timing"]["events"][0].update(text="洩漏逐字稿"), "時間軸不該帶逐字稿"),
    (lambda s: s["provenance"].pop("warnings"), "缺示警清單欄位"),
    (lambda s: s.update(schema_version=1), "版本不符"),
    (lambda s: s["provenance"]["ai_review"].pop("findings") if s["provenance"]["ai_review"] else s.update(schema_version=1), "缺 AI 發現欄位"),
])
def test_schema_rejects_broken_bundles(tmp_path, mutate, why):
    s = bundle_of(tmp_path)
    mutate(s)
    assert list(V.iter_errors(s)), why
