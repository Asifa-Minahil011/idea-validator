import json

import httpx
import respx

from src import github


@respx.mock
def test_one_topic_failing_does_not_stop_others():
    ok = {"body": json.dumps({"items": [{"id": 7, "name": "x", "html_url": "https://github.com/a/x"}]}),
          "blocked_spans": 0}
    route = respx.post(f"{github.TOOLS_URL}/fetch")
    route.side_effect = [httpx.Response(502), httpx.Response(200, json=ok)]
    records = github.scout(topics=["a", "b"])
    assert len(records) == 1 and records[0]["source_id"] == "7"


@respx.mock
def test_empty_source():
    respx.post(f"{github.TOOLS_URL}/fetch").mock(
        return_value=httpx.Response(200, json={"body": '{"items": []}', "blocked_spans": 0})
    )
    assert github.scout(topics=["a"]) == []
