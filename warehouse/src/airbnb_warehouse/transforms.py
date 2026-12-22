"""Clean the source fields and build the tables the dashboard needs."""

from __future__ import annotations

from typing import Iterable

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DateType,
    DecimalType,
    IntegerType,
    LongType,
    StringType,
    StructField,
    StructType,
)


CALENDAR_SCHEMA = StructType(
    [
        StructField("listing_id", LongType(), False),
        StructField("date", DateType(), False),
        StructField("available", StringType(), True),
        StructField("minimum_nights", IntegerType(), True),
        StructField("maximum_nights", IntegerType(), True),
    ]
)

REVIEW_SCHEMA = StructType(
    [
        StructField("listing_id", LongType(), False),
        StructField("review_id", LongType(), True),
        StructField("review_date", DateType(), True),
        StructField("reviewer_id", LongType(), True),
        StructField("reviewer_name", StringType(), True),
        StructField("comments", StringType(), True),
    ]
)


def _optional_column(df: DataFrame, name: str, data_type: str = "string") -> F.Column:
    """Convert a field to the requested type, or return NULL if the CSV omits it."""

    if name in df.columns:
        if data_type == "int":
            # CSV exports may represent whole-number counts as strings like "30.0".
            return F.regexp_replace(F.trim(F.col(name).cast("string")), r"\.0+$", "").cast("int")
        return F.col(name).cast(data_type)
    return F.lit(None).cast(data_type)


def money_to_decimal(column: F.Column) -> F.Column:
    """Parse currency-like strings such as '$1,234.50' into DECIMAL(12,2)."""

    cleaned = F.regexp_replace(column.cast("string"), r"[^0-9.\-]", "")
    return F.when(F.length(cleaned) > 0, cleaned.cast(DecimalType(12, 2)))


def tf_to_boolean(column: F.Column) -> F.Column:
    """Turn values like t and f into booleans. Leave unknown values NULL."""

    value = F.lower(F.trim(column.cast("string")))
    return (
        F.when(value.isin("t", "true", "1", "yes", "y"), F.lit(True))
        .when(value.isin("f", "false", "0", "no", "n"), F.lit(False))
        .otherwise(F.lit(None).cast(BooleanType()))
    )


def clean_listings(raw: DataFrame) -> DataFrame:
    """Select and type stable listing/host fields from Inside Airbnb."""

    selected = raw.select(
        F.col("id").cast("long").alias("listing_id"),
        F.col("host_id").cast("long").alias("host_id"),
        _optional_column(raw, "host_name").alias("host_name"),
        _optional_column(raw, "host_since", "date").alias("host_since"),
        tf_to_boolean(_optional_column(raw, "host_is_superhost")).alias("host_is_superhost"),
        tf_to_boolean(_optional_column(raw, "host_identity_verified")).alias(
            "host_identity_verified"
        ),
        _optional_column(raw, "host_listings_count", "int").alias("host_listings_count"),
        _optional_column(raw, "host_total_listings_count", "int").alias(
            "host_total_listings_count"
        ),
        _optional_column(raw, "name").alias("listing_name"),
        _optional_column(raw, "description").alias("description"),
        _optional_column(raw, "neighborhood_overview").alias("neighborhood_overview"),
        _optional_column(raw, "neighbourhood_group_cleansed").alias("borough"),
        _optional_column(raw, "neighbourhood_cleansed").alias("neighborhood"),
        _optional_column(raw, "latitude", "double").alias("latitude"),
        _optional_column(raw, "longitude", "double").alias("longitude"),
        _optional_column(raw, "property_type").alias("property_type"),
        _optional_column(raw, "room_type").alias("room_type"),
        _optional_column(raw, "accommodates", "int").alias("accommodates"),
        _optional_column(raw, "bathrooms", "double").alias("bathrooms"),
        _optional_column(raw, "bedrooms", "double").alias("bedrooms"),
        _optional_column(raw, "beds", "double").alias("beds"),
        _optional_column(raw, "amenities").alias("amenities_json"),
        money_to_decimal(_optional_column(raw, "price")).alias("listed_nightly_price"),
        _optional_column(raw, "minimum_nights", "int").alias("minimum_nights"),
        _optional_column(raw, "maximum_nights", "int").alias("maximum_nights"),
        tf_to_boolean(_optional_column(raw, "instant_bookable")).alias("instant_bookable"),
        _optional_column(raw, "number_of_reviews", "int").alias("number_of_reviews"),
        _optional_column(raw, "review_scores_rating", "double").alias(
            "review_scores_rating"
        ),
        _optional_column(raw, "estimated_occupancy_l365d", "double").alias(
            "source_estimated_occupancy_l365d"
        ),
        money_to_decimal(_optional_column(raw, "estimated_revenue_l365d")).alias(
            "source_estimated_revenue_l365d"
        ),
        _optional_column(raw, "last_scraped", "date").alias("last_scraped"),
    )

    return selected.filter(F.col("listing_id").isNotNull()).dropDuplicates(["listing_id"])


def build_dim_date(calendar: DataFrame) -> DataFrame:
    """Build a conformed calendar dimension from observed calendar dates."""

    return (
        calendar.select(F.col("date").alias("full_date"))
        .filter(F.col("full_date").isNotNull())
        .distinct()
        .withColumn("date_key", F.date_format("full_date", "yyyyMMdd").cast("int"))
        .withColumn("calendar_year", F.year("full_date"))
        .withColumn("calendar_quarter", F.quarter("full_date"))
        .withColumn("calendar_month", F.month("full_date"))
        .withColumn("month_name", F.date_format("full_date", "MMMM"))
        .withColumn("week_of_year", F.weekofyear("full_date"))
        .withColumn("day_of_month", F.dayofmonth("full_date"))
        .withColumn("day_of_week", F.dayofweek("full_date"))
        .withColumn("day_name", F.date_format("full_date", "EEEE"))
        .withColumn("is_weekend", F.dayofweek("full_date").isin(1, 7))
        .select(
            "date_key",
            "full_date",
            "calendar_year",
            "calendar_quarter",
            "calendar_month",
            "month_name",
            "week_of_year",
            "day_of_month",
            "day_of_week",
            "day_name",
            "is_weekend",
        )
    )


def build_dim_neighborhood(listings: DataFrame) -> DataFrame:
    """Give each borough and neighborhood pair a stable key for this snapshot."""

    window = Window.orderBy(F.col("borough"), F.col("neighborhood"))
    return (
        listings.select("borough", "neighborhood")
        .filter(F.col("neighborhood").isNotNull())
        .distinct()
        .withColumn("neighborhood_key", F.row_number().over(window))
        .select("neighborhood_key", "borough", "neighborhood")
    )


def build_dim_host(listings: DataFrame, hosts: DataFrame | None = None) -> DataFrame:
    """Keep one row per host and count their listings in this NYC snapshot."""

    nyc_counts = listings.groupBy("host_id").agg(
        F.count("*").cast("int").alias("nyc_listing_count")
    )
    if hosts is not None:
        require_columns(hosts, ["host_id", "host_name", "host_location", "host_is_superhost",
                                "host_identity_verified", "host_listings_count"], "cleaned hosts")
        cleaned = hosts.select(
            F.col("host_id").cast("long").alias("host_id"),
            "host_name",
            "host_location",
            tf_to_boolean(F.col("host_is_superhost")).alias("host_is_superhost"),
            tf_to_boolean(F.col("host_identity_verified")).alias("host_identity_verified"),
            _optional_column(hosts, "host_listings_count", "int").alias("host_listings_count"),
            F.lit(None).cast("date").alias("host_since"),
            F.lit(None).cast("int").alias("host_total_listings_count"),
            F.lit(None).cast("date").alias("last_scraped"),
        )
        if cleaned.groupBy("host_id").count().where("host_id IS NULL OR count > 1").take(1):
            raise ValueError("hosts_clean.csv contains null or duplicate host IDs")
        return (
            cleaned.join(nyc_counts, "host_id", "left")
            .withColumn("host_key", F.col("host_id"))
            .fillna({"nyc_listing_count": 0})
        )

    window = Window.partitionBy("host_id").orderBy(
        F.col("last_scraped").desc_nulls_last(), F.col("listing_id")
    )
    return (
        listings.filter(F.col("host_id").isNotNull())
        .withColumn("_rank", F.row_number().over(window))
        .filter(F.col("_rank") == 1)
        .select(
            F.col("host_id").alias("host_key"),
            "host_id",
            "host_name",
            "host_since",
            "host_is_superhost",
            "host_identity_verified",
            "host_listings_count",
            "host_total_listings_count",
            "last_scraped",
        )
        .withColumn("host_location", F.lit(None).cast("string"))
        .join(nyc_counts, "host_id", "inner")
    )


def build_dim_listing(listings: DataFrame, neighborhoods: DataFrame) -> DataFrame:
    """Keep one row per listing and add the key for its neighborhood."""

    return (
        listings.join(neighborhoods, ["borough", "neighborhood"], "left")
        .select(
            F.col("listing_id").alias("listing_key"),
            "listing_id",
            F.col("host_id").alias("host_key"),
            "neighborhood_key",
            "listing_name",
            "property_type",
            "room_type",
            "accommodates",
            "bathrooms",
            "bedrooms",
            "beds",
            "latitude",
            "longitude",
            "amenities_json",
            "listed_nightly_price",
            "minimum_nights",
            "maximum_nights",
            "instant_bookable",
            "number_of_reviews",
            "review_scores_rating",
            "source_estimated_occupancy_l365d",
            "source_estimated_revenue_l365d",
            "last_scraped",
        )
    )


def build_fact_availability(
    calendar: DataFrame, listings: DataFrame, dates: DataFrame
) -> DataFrame:
    """Build one listing-date fact row from calendar availability.

    Inside Airbnb cannot distinguish a true booking from a host-blocked date. The
    proxy columns are deliberately named to preserve that limitation.
    """

    listing_prices = listings.select(
        "listing_id", F.col("listed_nightly_price").alias("nightly_price_proxy")
    )
    date_keys = dates.select("date_key", "full_date", "calendar_year", "calendar_month")

    return (
        calendar.filter(F.col("listing_id").isNotNull() & F.col("date").isNotNull())
        .dropDuplicates(["listing_id", "date"])
        .withColumn("available_flag", tf_to_boolean(F.col("available")))
        .withColumn(
            "unavailable_or_blocked_flag",
            F.when(F.col("available_flag") == F.lit(False), F.lit(True))
            .when(F.col("available_flag") == F.lit(True), F.lit(False))
            .otherwise(F.lit(None).cast("boolean")),
        )
        .join(listing_prices, "listing_id", "left")
        .join(date_keys, F.col("date") == F.col("full_date"), "left")
        .withColumn(
            "estimated_revenue_upper_bound",
            F.when(
                F.col("unavailable_or_blocked_flag") == F.lit(True),
                F.col("nightly_price_proxy"),
            )
            .otherwise(F.lit(0))
            .cast(DecimalType(12, 2)),
        )
        .withColumn("occupancy_proxy_method", F.lit("calendar_unavailable_or_host_blocked"))
        .select(
            F.col("listing_id").alias("listing_key"),
            "date_key",
            "available_flag",
            "unavailable_or_blocked_flag",
            "minimum_nights",
            "maximum_nights",
            (F.col("minimum_nights") > F.col("maximum_nights")).alias("stay_restriction_inconsistent"),
            "nightly_price_proxy",
            "estimated_revenue_upper_bound",
            "occupancy_proxy_method",
            "calendar_year",
            "calendar_month",
        )
    )


def clean_reviews(raw: DataFrame) -> DataFrame:
    """Clean detailed review rows for RAG handoff and warehouse aggregates."""

    renamed = raw
    if "id" in raw.columns and "review_id" not in raw.columns:
        renamed = renamed.withColumnRenamed("id", "review_id")
    if "date" in renamed.columns and "review_date" not in renamed.columns:
        renamed = renamed.withColumnRenamed("date", "review_date")

    return (
        renamed.select(
            F.col("listing_id").cast("long").alias("listing_id"),
            F.col("review_id").cast("long").alias("review_id"),
            F.col("review_date").cast("date").alias("review_date"),
            _optional_column(renamed, "reviewer_id", "long").alias("reviewer_id"),
            _optional_column(renamed, "reviewer_name").alias("reviewer_name"),
            F.trim(_optional_column(renamed, "comments")).alias("comments"),
        )
        .filter(F.col("listing_id").isNotNull() & F.col("review_id").isNotNull())
        .dropDuplicates(["review_id"])
    )


def build_fact_review_daily(reviews: DataFrame, dates: DataFrame) -> DataFrame:
    """Count how many reviews each listing received on each review date."""

    date_keys = dates.select("date_key", F.col("full_date").alias("review_date"))
    return (
        reviews.join(date_keys, "review_date", "left")
        .groupBy(F.col("listing_id").alias("listing_key"), "date_key")
        .agg(
            F.count("review_id").cast("int").alias("review_count"),
            F.sum(F.length("comments")).cast("long").alias("review_character_count"),
        )
    )


def require_columns(df: DataFrame, required: Iterable[str], dataset_name: str) -> None:
    """Raise a clear error if an input dataset is missing required columns."""

    missing = sorted(set(required) - set(df.columns))
    if missing:
        raise ValueError(f"{dataset_name} is missing required columns: {', '.join(missing)}")
