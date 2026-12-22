"""Copy the Parquet tables to MySQL or Amazon RDS in foreign-key order."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


TABLE_ORDER = [
    "dim_date",
    "dim_neighborhood",
    "dim_host",
    "dim_listing",
    "fact_availability",
    "fact_review_daily",
]
PRIMARY_KEYS = {
    "dim_date": ["date_key"],
    "dim_neighborhood": ["neighborhood_key"],
    "dim_host": ["host_key"],
    "dim_listing": ["listing_key"],
    "fact_availability": ["listing_key", "date_key"],
    "fact_review_daily": ["listing_key", "date_key"],
    "dim_listing_rating": ["listing_key"],
    "dim_listing_metadata": ["listing_key"],
    "neighborhood_monthly_summary": ["neighborhood_key", "calendar_year", "calendar_month"],
}
DASHBOARD_TABLES = ("dim_listing_rating", "dim_listing_metadata", "neighborhood_monthly_summary")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--warehouse", default="data/warehouse")
    parser.add_argument("--jdbc-url", default=os.getenv("AIRBNB_DW_JDBC_URL"))
    parser.add_argument("--jdbc-user", default=os.getenv("AIRBNB_DW_USER"))
    parser.add_argument("--password-env", default="AIRBNB_DW_PASSWORD")
    parser.add_argument("--driver", default="com.mysql.cj.jdbc.Driver")
    parser.add_argument("--mode", choices=["append", "overwrite"], default="append")
    parser.add_argument("--batch-size", type=int, default=10_000)
    parser.add_argument("--num-partitions", type=int, default=8)
    table_selection = parser.add_mutually_exclusive_group()
    table_selection.add_argument(
        "--include-host-analytics", action="store_true",
        help="Load the detailed listing ratings table used by the source Superhost view",
    )
    table_selection.add_argument(
        "--listing-metadata-only", action="store_true",
        help="Load only the separate description and URL table for an existing warehouse",
    )
    table_selection.add_argument(
        "--include-dashboard-tables", action="store_true",
        help="Also load detailed ratings, listing metadata, and the neighborhood/month summary",
    )
    parser.add_argument(
        "--resume", action="store_true",
        help="Append missing keys after a stopped load of the same Parquet snapshot",
    )
    return parser.parse_args()


def missing_rows(
    spark: SparkSession, frame: DataFrame, table: str, jdbc: dict[str, str]
) -> DataFrame:
    keys = PRIMARY_KEYS[table]

    def read(query: str) -> DataFrame:
        return spark.read.format("jdbc").options(**jdbc, query=query).load()

    if table not in {"fact_availability", "fact_review_daily"}:
        existing = read(f"SELECT {', '.join(keys)} FROM {table}")
        return frame.join(F.broadcast(existing), keys, "left_anti")

    # Skip listings whose rows are already loaded. For a partly loaded listing,
    # check its date keys so we only send the missing rows.
    counts = read(
        f"SELECT listing_key, COUNT(*) AS loaded_rows FROM {table} GROUP BY listing_key"
    )
    expected = frame.groupBy("listing_key").agg(F.count("*").alias("expected_rows"))
    coverage = expected.join(counts, "listing_key", "full").cache()
    if coverage.where("expected_rows IS NULL OR loaded_rows > expected_rows").take(1):
        raise ValueError(f"Existing {table} rows do not match this Parquet snapshot")
    complete = coverage.where("loaded_rows = expected_rows").select("listing_key")
    result = frame.join(F.broadcast(complete), "listing_key", "left_anti")
    partial = [
        int(row.listing_key) for row in coverage
        .where("loaded_rows < expected_rows").select("listing_key").collect()
    ]
    if partial:
        listing_filter = ",".join(map(str, partial))
        existing = read(
            f"SELECT listing_key, date_key FROM {table} "
            f"WHERE listing_key IN ({listing_filter})"
        )
        result = result.join(existing, keys, "left_anti")
    return result


def main() -> None:
    args = parse_args()
    password = os.getenv(args.password_env)
    if not args.jdbc_url or not args.jdbc_user or password is None:
        raise ValueError(
            "Set AIRBNB_DW_JDBC_URL, AIRBNB_DW_USER, and AIRBNB_DW_PASSWORD "
            "or pass the corresponding arguments."
        )
    if args.resume and args.mode != "append":
        raise ValueError("--resume requires append mode")
    if args.listing_metadata_only and args.mode != "append":
        raise ValueError("--listing-metadata-only requires append mode to preserve the table and its key")
    if args.include_dashboard_tables and args.mode != "append":
        raise ValueError("--include-dashboard-tables requires append mode to preserve foreign keys")

    root = Path(args.warehouse).resolve()
    tables = TABLE_ORDER.copy()
    if args.listing_metadata_only:
        if not (root / "dim_listing_metadata").is_dir():
            raise FileNotFoundError("Build dim_listing_metadata from the matching staged listings first.")
        tables = ["dim_listing_metadata"]
    elif args.include_host_analytics:
        if not (root / "dim_listing_rating").is_dir():
            raise FileNotFoundError("Build dim_listing_rating from the matching staged listings first.")
        tables.insert(tables.index("dim_listing") + 1, "dim_listing_rating")
    elif args.include_dashboard_tables:
        missing = [name for name in DASHBOARD_TABLES if not (root / name).is_dir()]
        if missing:
            raise FileNotFoundError(f"Build the dashboard inputs first: {', '.join(missing)}")
        first = tables.index("dim_listing") + 1
        tables[first:first] = DASHBOARD_TABLES
    jdbc = {
        "url": args.jdbc_url,
        "user": args.jdbc_user,
        "password": password,
        "driver": args.driver,
    }
    spark = SparkSession.builder.appName("airbnb-parquet-to-mysql").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        for table in tables:
            path = root / table
            if not path.exists():
                print(f"Skipping missing optional table: {table}")
                continue
            frame = spark.read.parquet(str(path))
            if args.resume:
                frame = missing_rows(spark, frame, table, jdbc)
            if table == "fact_availability":
                frame = frame.drop("calendar_year", "calendar_month")
                frame = frame.repartitionByRange(
                    args.num_partitions, "listing_key", "date_key"
                ).sortWithinPartitions("listing_key", "date_key")
            else:
                frame = frame.repartition(min(args.num_partitions, 4))
            print(f"Loading {table}", flush=True)
            (
                frame.write.format("jdbc")
                .mode(args.mode)
                .options(**jdbc)
                .option("dbtable", table)
                .option("batchsize", str(args.batch_size))
                .option("isolationLevel", "READ_COMMITTED")
                .save()
            )
            print(f"Loaded {table}", flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

