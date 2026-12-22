from airbnb_warehouse.extract_oltp import listing_predicates


def test_listing_predicates_cover_large_ids_without_overlapping():
    keys = [11, 12, 14, 9_007_199_254_740_993, 9_007_199_254_741_002]
    assert listing_predicates(keys, 2) == [
        "`listing_id` < 14",
        "`listing_id` >= 14 AND `listing_id` < 9007199254741002",
        "`listing_id` >= 9007199254741002",
    ]


def test_small_source_uses_one_read():
    assert listing_predicates([11, 12], 750) == ["1 = 1"]
