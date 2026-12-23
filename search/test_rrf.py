import pytest

from rrf import rrf


def ids(results):
    return [r["id"] for r in results]


def test_docstring_example():
    out = rrf([[{"id": "A"}, {"id": "B"}], [{"id": "B"}, {"id": "C"}]], k=60)
    assert ids(out) == ["B", "A", "C"]
    assert out[0]["rrf_score"] == pytest.approx(1 / 62 + 1 / 61)


def test_limit_and_keeps_fields():
    a = [{"id": i, "content": f"a{i}"} for i in range(20)]
    out = rrf([a], limit=5)
    assert ids(out) == [0, 1, 2, 3, 4]
    assert out[0]["content"] == "a0"


def test_ties_break_by_id():
    # 2 is 1st in one list, 1 is 1st in the other: equal scores.
    out = rrf([[{"id": 2}], [{"id": 1}]])
    assert ids(out) == [1, 2]


def test_empty_lists():
    assert rrf([[], []]) == []


def test_found_by_both_beats_top_of_one():
    keyword = [{"id": "x"}] + [{"id": f"k{i}"} for i in range(5)] + [{"id": "both"}]
    vector = [{"id": "y"}] + [{"id": f"v{i}"} for i in range(5)] + [{"id": "both"}]
    out = rrf([keyword, vector])
    assert ids(out)[0] == "both"  # 2/(60+7) > 1/(60+1)
