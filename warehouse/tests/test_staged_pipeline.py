from datetime import date, datetime
from decimal import Decimal

from airbnb_warehouse.pipeline import read_calendar, read_listings, read_reviews, staged_table_path
from airbnb_warehouse.transforms import build_dim_date, build_fact_availability, clean_listings, clean_reviews


def test_staged_table_path_preserves_hadoop_uris():
    assert staged_table_path("hdfs://localhost:9000/airbnb/stage/", "listings") == (
        "hdfs://localhost:9000/airbnb/stage/listings"
    )
    assert staged_table_path("hdfs:///", "reviews") == "hdfs:///reviews"


def test_staged_tables_keep_ids_dates_and_prices(spark, tmp_path):
    listing_id = 9_007_199_254_740_993
    host_id = 9_007_199_254_740_995
    day = date(2026, 9, 15)
    listing_path = staged_table_path(str(tmp_path), "listings")
    calendar_path = staged_table_path(str(tmp_path), "calendar")
    review_path = staged_table_path(str(tmp_path), "reviews")
    spark.createDataFrame(
        [(listing_id, host_id, "Test listing", "Brooklyn", "Bushwick", Decimal("100.50"))],
        ["listing_id", "host_id", "listing_name", "borough", "neighbourhood", "price"],
    ).write.parquet(listing_path)
    spark.createDataFrame(
        [(listing_id, datetime(2026, 9, 15, 12), False, 2, 30)],
        ["listing_id", "date", "available", "minimum_nights", "maximum_nights"],
    ).write.parquet(calendar_path)
    spark.createDataFrame(
        [(listing_id, listing_id + 1, day, "Example review\nSecond line")],
        ["listing_id", "review_id", "date", "comments"],
    ).write.parquet(review_path)

    listings = clean_listings(read_listings(spark, listing_path, parquet=True))
    calendar = read_calendar(spark, calendar_path, parquet=True)
    reviews = clean_reviews(read_reviews(spark, review_path, parquet=True))

    listing = listings.first()
    assert (listing.listing_id, listing.host_id) == (listing_id, host_id)
    assert listing.neighborhood == "Bushwick"
    assert listing.listed_nightly_price == Decimal("100.50")
    assert calendar.first().date == day
    review = reviews.first()
    assert (review.listing_id, review.review_id, review.review_date) == (listing_id, listing_id + 1, day)
    assert review.comments == "Example review\nSecond line"
    fact = build_fact_availability(calendar, listings, build_dim_date(calendar)).first()
    assert fact.listing_key == listing_id
    assert fact.date_key == 20260915
    assert fact.unavailable_or_blocked_flag is True
