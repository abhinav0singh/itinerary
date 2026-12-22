from eval.ari.compare_repro import compare


def test_equal_and_unequal():
    a = {"records_sha256": "x", "results": {"m": 1}}
    assert compare(a, dict(a))["all_equal"]
    r = compare(a, {"records_sha256": "y", "results": {"m": 1}})
    assert not r["all_equal"] and r["fields_equal"] == {"records_sha256": False, "results": True}
    assert not compare(a, {"records_sha256": "x"})["all_equal"]   # missing field counts as unequal
