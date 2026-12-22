from decimal import Decimal

from airbnb_warehouse.neighborhood_summary import build_summary


def test_summary_counts_listings_once_and_preserves_missing_measures(spark):
    availability = spark.createDataFrame(
        [
            (1, 20260901, Decimal("25.00"), False, Decimal("0.00")),
            (1, 20260902, None, True, None),
            (2, 20260902, Decimal("70.00"), None, None),
            (1, 20261001, None, None, None),
            (3, 20261001, Decimal("90.00"), True, Decimal("90.00")),
        ],
        ["listing_key", "date_key", "nightly_price_proxy", "unavailable_or_blocked_flag",
         "estimated_revenue_upper_bound"],
    )
    listings = spark.createDataFrame([(1, 10), (2, 10), (3, None)], ["listing_key", "neighborhood_key"])
    neighborhoods = spark.createDataFrame([(10,)], ["neighborhood_key"])
    dates = spark.createDataFrame(
        [(20260901, 2026, 9), (20260902, 2026, 9), (20261001, 2026, 10)],
        ["date_key", "calendar_year", "calendar_month"],
    )

    september, october = build_summary(availability, listings, neighborhoods, dates).orderBy(
        "calendar_month"
    ).collect()

    assert (september.listing_nights, september.active_listings) == (3, 2)
    assert (september.nightly_price_sum, september.priced_nights) == (Decimal("95.00"), 2)
    assert (september.unavailable_or_blocked_nights, september.classified_nights) == (1, 2)
    assert september.estimated_revenue_upper_bound_sum == Decimal("0.00")
    assert (october.listing_nights, october.active_listings) == (1, 1)
    assert (october.nightly_price_sum, october.priced_nights) == (None, 0)
    assert (october.unavailable_or_blocked_nights, october.classified_nights) == (0, 0)
    assert october.estimated_revenue_upper_bound_sum is None
