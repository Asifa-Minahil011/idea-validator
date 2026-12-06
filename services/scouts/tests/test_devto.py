import json

import httpx
import respx

from src import devto


@respx.mock
def test_failed_tag_does_not_stop_others():
    ok = {"body": json.dumps([{"id": 9, "title": "t", "url": "https://dev.to/a/t"}]),
          "blocked_spans": 0}
    route = respx.post(f"{devto.TOOLS_URL}/fetch")
    route.side_effect = [httpx.Response(502), httpx.Response(200, json=ok),
                         httpx.Response(200, json={"body": "[]", "blocked_spans": 0})]
    records = devto.scout(tags=["a", "b"], pages=2)
    assert len(records) == 1 and records[0]["source_id"] == "9"


@respx.mock
def test_empty_source():
    respx.post(f"{devto.TOOLS_URL}/fetch").mock(
        return_value=httpx.Response(200, json={"body": "[]", "blocked_spans": 0})
    )
    assert devto.scout(tags=["a"]) == []
