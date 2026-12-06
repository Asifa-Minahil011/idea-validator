from src.fusion import rerank, rrf


def test_rrf_prefers_items_in_both_lists():
    s = rrf([["a", "b", "c"], ["b", "d"]])
    assert max(s, key=s.get) == "b"


def test_rrf_single_list_keeps_order():
    s = rrf([["x", "y"]])
    assert s["x"] > s["y"]


def test_rerank_boosts_name_match():
    hits = [{"name": "Other tool", "score": 0.0100},
            {"name": "Notion clone", "score": 0.0095}]
    out = rerank("notion", hits)
    assert out[0]["name"] == "Notion clone"
