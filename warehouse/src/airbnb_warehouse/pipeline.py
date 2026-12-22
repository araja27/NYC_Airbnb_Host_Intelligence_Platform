"""Build Parquet warehouse tables from staged database extracts or source CSVs."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from airbnb_warehouse.transforms import (
    CALENDAR_SCHEMA,
    build_dim_date,
    build_dim_host,
    build_dim_listing,
    build_dim_neighborhood,
    build_fact_availability,
    build_fact_review_daily,
    clean_listings,
    clean_reviews,
    require_columns,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the Airbnb NYC curated layer and star-schema warehouse."
    )
    parser.add_argument(
        "--staging-root",
        help="Local path or Hadoop filesystem URI containing listings, hosts, calendar, and reviews Parquet",
    )
    parser.add_argument("--source-snapshot", help="Label for the input snapshot in the metrics report")
    parser.add_argument("--listings", help="Path to listings.csv or .csv.gz")
    parser.add_argument("--calendar", help="Path to calendar.csv or .csv.gz")
    parser.add_argument("--reviews", help="Optional path to detailed reviews.csv or .csv.gz")
    parser.add_argument("--hosts", help="Path to the team's hosts_clean.csv")
    parser.add_argument("--listing-lookup", help="Optional listing_lookup.csv for key validation")
    parser.add_argument("--output", default="data/warehouse", help="Output warehouse directory")
    parser.add_argument("--master", default="local[*]", help="Spark master URL")
    parser.add_argument("--shuffle-partitions", type=int, default=24)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--jdbc-url", help="Optional JDBC target, e.g. jdbc:mysql://localhost:3306/airbnb_dw"
    )
    parser.add_argument("--jdbc-user", default=os.getenv("AIRBNB_DW_USER"))
    parser.add_argument(
        "--jdbc-password-env",
        default="AIRBNB_DW_PASSWORD",
        help="Environment variable containing the JDBC password",
    )
    parser.add_argument("--jdbc-driver", default="com.mysql.cj.jdbc.Driver")
    args = parser.parse_args()
    if args.staging_root:
        if any((args.listings, args.calendar, args.hosts, args.reviews, args.listing_lookup)):
            parser.error("--staging-root cannot be combined with individual CSV inputs")
    elif not (args.listings and args.calendar):
        parser.error("Supply --staging-root or both --listings and --calendar")
    return args


def staged_table_path(root: str, table: str) -> str:
    """Keep the Hadoop filesystem URI intact when adding a table name."""
    separator = "" if root.endswith("/") else "/"
    return f"{root}{separator}{table}"


def create_spark(master: str, shuffle_partitions: int) -> SparkSession:
    return (
        SparkSession.builder.appName("airbnb-nyc-warehouse")
        .master(master)
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


def read_text_csv(spark: SparkSession, path: str) -> DataFrame:
    # A description or review can contain line breaks inside a quoted field.
    return (
        spark.read.option("header", True)
        .option("multiLine", True)
        .option("quote", '"')
        .option("escape", '"')
        .option("mode", "FAILFAST")
        .csv(path)
    )


def read_listings(spark: SparkSession, path: str, *, parquet: bool = False) -> DataFrame:
    raw = spark.read.parquet(path) if parquet else read_text_csv(spark, path)
    if "listing_id" in raw.columns:
        # Accept the source cleaned headers and keep the same column names below.
        require_columns(raw, ["listing_id", "host_id", "listing_name", "borough", "neighbourhood"], "cleaned listings")
        raw = raw.withColumnsRenamed({
            "listing_id": "id",
            "listing_name": "name",
            "borough": "neighbourhood_group_cleansed",
            "neighbourhood": "neighbourhood_cleansed",
        })
    require_columns(
        raw,
        ["id", "host_id", "neighbourhood_cleansed", "neighbourhood_group_cleansed"],
        "listings",
    )
    return raw


def read_calendar(spark: SparkSession, path: str, *, parquet: bool = False) -> DataFrame:
    if not parquet:
        return spark.read.option("header", True).schema(CALENDAR_SCHEMA).csv(path)

    raw = spark.read.parquet(path)
    require_columns(raw, CALENDAR_SCHEMA.fieldNames(), "calendar")
    # Match the CSV path, including date-only keys and the existing flag parser.
    return raw.select(*(F.col(field.name).cast(field.dataType) for field in CALENDAR_SCHEMA))


def read_reviews(spark: SparkSession, path: str, *, parquet: bool = False) -> DataFrame:
    raw = spark.read.parquet(path) if parquet else read_text_csv(spark, path)
    review_id = "review_id" if "review_id" in raw.columns else "id"
    require_columns(raw, ["listing_id", review_id, "date", "comments"], "reviews")
    return raw


def validate_listing_lookup(lookup: DataFrame, listings: DataFrame) -> None:
    keys = ["listing_id", "host_id"]
    require_columns(lookup, keys, "listing lookup")
    actual = lookup.select(*(F.col(key).cast("long").alias(key) for key in keys))
    expected = listings.select(*keys)
    if actual.exceptAll(expected).take(1) or expected.exceptAll(actual).take(1):
        raise ValueError("listing_lookup.csv does not match the listing and host IDs")


def write_parquet(df: DataFrame, path: Path, partition_by: list[str] | None = None) -> None:
    writer = df.write.mode("overwrite").option("compression", "snappy")
    if partition_by:
        writer = writer.partitionBy(*partition_by)
    writer.parquet(str(path))


def write_jdbc(
    tables: dict[str, DataFrame],
    jdbc_url: str,
    user: str | None,
    password: str | None,
    driver: str,
) -> None:
    if not user or password is None:
        raise ValueError("JDBC output requires --jdbc-user and the configured password environment variable")
    for table_name, frame in tables.items():
        # MySQL gets the year and month from dim_date.
        sql_frame = (
            frame.drop("calendar_year", "calendar_month")
            if table_name == "fact_availability" else frame
        )
        (
            sql_frame.write.format("jdbc")
            .mode("append")
            .option("url", jdbc_url)
            .option("dbtable", table_name)
            .option("user", user)
            .option("password", password)
            .option("driver", driver)
            .option("batchsize", "10000")
            .save()
        )


def main() -> None:
    args = parse_args()
    output = Path(args.output).resolve()
    if output.exists() and any(output.iterdir()):
        if not args.overwrite:
            raise FileExistsError(f"Output is not empty: {output}. Pass --overwrite to replace it.")
        shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)

    spark = create_spark(args.master, args.shuffle_partitions)
    spark.sparkContext.setLogLevel("WARN")

    try:
        parquet = bool(args.staging_root)
        if args.staging_root:
            listing_path = staged_table_path(args.staging_root, "listings")
            calendar_path = staged_table_path(args.staging_root, "calendar")
            review_path = staged_table_path(args.staging_root, "reviews")
            host_path = staged_table_path(args.staging_root, "hosts")
        else:
            listing_path, calendar_path = args.listings, args.calendar
            review_path, host_path = args.reviews, args.hosts

        raw_listings = read_listings(spark, listing_path, parquet=parquet)
        raw_calendar = read_calendar(spark, calendar_path, parquet=parquet)

        listings = clean_listings(raw_listings).cache()
        if args.listing_lookup:
            validate_listing_lookup(read_text_csv(spark, args.listing_lookup), listings)
        calendar = raw_calendar.cache()

        reviews = None
        date_source = calendar.select("date")
        if review_path:
            reviews = clean_reviews(read_reviews(spark, review_path, parquet=parquet)).cache()
            date_source = date_source.unionByName(
                reviews.select(F.col("review_date").alias("date"))
            )

        dim_date = build_dim_date(date_source).cache()
        dim_neighborhood = build_dim_neighborhood(listings).cache()
        hosts = None
        if host_path:
            hosts = spark.read.parquet(host_path) if parquet else read_text_csv(spark, host_path)
        dim_host = build_dim_host(listings, hosts).cache()
        if listings.select("host_id").where("host_id IS NOT NULL").distinct().join(
            dim_host.select("host_id"), "host_id", "left_anti"
        ).take(1):
            raise ValueError("The listing dimension contains a host missing from the host dimension")
        dim_listing = build_dim_listing(listings, dim_neighborhood).cache()
        fact_availability = build_fact_availability(calendar, listings, dim_date)

        tables: dict[str, DataFrame] = {
            "dim_date": dim_date,
            "dim_neighborhood": dim_neighborhood,
            "dim_host": dim_host,
            "dim_listing": dim_listing,
            "fact_availability": fact_availability,
        }

        if reviews is not None:
            fact_review_daily = build_fact_review_daily(reviews, dim_date)
            tables["fact_review_daily"] = fact_review_daily
            write_parquet(reviews, output / "curated_reviews")

        for table_name, frame in tables.items():
            partition_by = (
                ["calendar_year", "calendar_month"]
                if table_name == "fact_availability"
                else None
            )
            write_parquet(frame, output / table_name, partition_by)

        counts = {table_name: frame.count() for table_name, frame in tables.items()}
        if parquet:
            source_snapshot = args.source_snapshot or "Staged Parquet"
        else:
            source_snapshot = args.source_snapshot or (
                "Airbnb_Cleaned_Data_v2" if args.hosts else "Inside Airbnb NYC 2026-09-14"
            )
        metrics = {
            "source_snapshot": source_snapshot,
            "listing_lookup_keys_verified": bool(args.listing_lookup),
            "grain": {
                "fact_availability": "one listing per calendar date",
                "fact_review_daily": "one listing per review date",
            },
            "row_counts": counts,
            "occupancy_caveat": (
                "An unavailable calendar date may be booked or host-blocked; "
                "unavailable_or_blocked_flag is only an occupancy proxy."
            ),
        }
        if args.staging_root:
            metrics["source_staging_root"] = args.staging_root
        (output / "pipeline_metrics.json").write_text(
            json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

        if args.jdbc_url:
            password = os.getenv(args.jdbc_password_env)
            write_jdbc(tables, args.jdbc_url, args.jdbc_user, password, args.jdbc_driver)

        print(json.dumps(metrics, indent=2, sort_keys=True))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

