import json

import httpx
import respx

from src import hn


@respx.mock
def test_source_failure_keeps_earlier_pages():
    ok = {"body": json.dumps({"hits": [{"objectID": "1", "title": "A"}]}),
          "blocked_spans": 0}
    route = respx.post(f"{hn.TOOLS_URL}/fetch")
    route.side_effect = [httpx.Response(200, json=ok), httpx.Response(502)]
    records = hn.scout(pages=3, per_page=1)
    assert len(records) == 1 and records[0]["source_id"] == "1"


@respx.mock
def test_empty_source_returns_nothing():
    respx.post(f"{hn.TOOLS_URL}/fetch").mock(
        return_value=httpx.Response(200, json={"body": '{"hits": []}', "blocked_spans": 0})
    )
    assert hn.scout(pages=3) == []
