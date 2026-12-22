from __future__ import annotations

from datetime import date

from airbnb_warehouse.transforms import (
    build_dim_date,
    build_dim_listing,
    build_dim_neighborhood,
    build_fact_availability,
    clean_listings,
)


def test_clean_listings_parses_price_and_flags(spark):
    raw = spark.createDataFrame(
        [
            {
                "id": "101",
                "host_id": "501",
                "host_name": "Host",
                "host_is_superhost": "t",
                "host_identity_verified": "f",
                "name": "Test listing",
                "neighbourhood_group_cleansed": "Brooklyn",
                "neighbourhood_cleansed": "Bushwick",
                "price": "$1,234.50",
                "instant_bookable": "true",
                "last_scraped": "2026-09-14",
            }
        ]
    )

    row = clean_listings(raw).first()
    assert row.listing_id == 101
    assert row.host_is_superhost is True
    assert row.host_identity_verified is False
    assert str(row.listed_nightly_price) == "1234.50"
    assert row.instant_bookable is True


def test_star_dimensions_and_availability_fact(spark):
    raw_listings = spark.createDataFrame(
        [
            {
                "id": "101",
                "host_id": "501",
                "host_name": "Host",
                "neighbourhood_group_cleansed": "Brooklyn",
                "neighbourhood_cleansed": "Bushwick",
                "price": "$100.00",
                "last_scraped": "2026-09-14",
            }
        ]
    )
    listings = clean_listings(raw_listings)
    calendar = spark.createDataFrame(
        [
            (101, date(2026, 9, 15), "t", 2, 30),
            (101, date(2026, 9, 16), "f", 2, 30),
        ],
        ["listing_id", "date", "available", "minimum_nights", "maximum_nights"],
    )

    dates = build_dim_date(calendar)
    neighborhoods = build_dim_neighborhood(listings)
    listing_dim = build_dim_listing(listings, neighborhoods)
    fact = build_fact_availability(calendar, listings, dates)

    assert dates.count() == 2
    assert neighborhoods.first().neighborhood == "Bushwick"
    assert listing_dim.first().neighborhood_key == 1

    facts = {row.date_key: row for row in fact.collect()}
    assert facts[20260915].available_flag is True
    assert facts[20260915].unavailable_or_blocked_flag is False
    assert str(facts[20260915].estimated_revenue_upper_bound) == "0.00"
    assert facts[20260916].unavailable_or_blocked_flag is True
    assert str(facts[20260916].estimated_revenue_upper_bound) == "100.00"

