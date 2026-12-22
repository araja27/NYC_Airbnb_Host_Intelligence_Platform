"""Check the local warehouse for missing links, duplicate keys, and bad flags."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--warehouse", default="data/warehouse")
    parser.add_argument("--master", default="local[*]")
    parser.add_argument("--min-calendar-rows", type=int, default=1_000_000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = Path(args.warehouse).resolve()
    spark = SparkSession.builder.appName("airbnb-warehouse-validation").master(args.master).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        listing = spark.read.parquet(str(root / "dim_listing"))
        date = spark.read.parquet(str(root / "dim_date"))
        fact = spark.read.parquet(str(root / "fact_availability"))

        availability_counts = fact.agg(
            F.count("*").alias("total"),
            F.count(F.when(F.col("available_flag"), 1)).alias("available"),
            F.count(F.when(F.col("unavailable_or_blocked_flag"), 1)).alias("unavailable"),
        ).first()
        fact_count = availability_counts["total"]
        duplicate_fact_keys = (
            fact.groupBy("listing_key", "date_key").count().filter(F.col("count") > 1).count()
        )
        orphan_listings = fact.join(listing.select("listing_key"), "listing_key", "left_anti").count()
        orphan_dates = fact.join(date.select("date_key"), "date_key", "left_anti").count()
        invalid_flags = fact.filter(
            F.col("available_flag").isNotNull()
            & F.col("unavailable_or_blocked_flag").isNotNull()
            & (F.col("available_flag") == F.col("unavailable_or_blocked_flag"))
        ).count()

        review_checks = {}
        review_fact_path = root / "fact_review_daily"
        if review_fact_path.exists():
            review_fact = spark.read.parquet(str(review_fact_path))
            review_checks = {
                "fact_review_daily_rows": review_fact.count(),
                "duplicate_review_fact_keys": review_fact.groupBy(
                    "listing_key", "date_key"
                )
                .count()
                .filter(F.col("count") > 1)
                .count(),
                "orphan_review_listing_keys": review_fact.join(
                    listing.select("listing_key"), "listing_key", "left_anti"
                ).count(),
                "orphan_review_date_keys": review_fact.join(
                    date.select("date_key"), "date_key", "left_anti"
                ).count(),
            }

        curated_reviews_path = root / "curated_reviews"
        if curated_reviews_path.exists():
            review_checks["curated_review_rows"] = spark.read.parquet(
                str(curated_reviews_path)
            ).count()

        report = {
            "fact_availability_rows": fact_count,
            "available_listing_nights": availability_counts["available"],
            "unavailable_listing_nights": availability_counts["unavailable"],
            "unclassified_listing_nights": (
                fact_count - availability_counts["available"] - availability_counts["unavailable"]
            ),
            "meets_one_million_requirement": fact_count >= args.min_calendar_rows,
            "duplicate_fact_keys": duplicate_fact_keys,
            "orphan_listing_keys": orphan_listings,
            "orphan_date_keys": orphan_dates,
            "invalid_inverse_availability_flags": invalid_flags,
            **review_checks,
        }
        if "stay_restriction_inconsistent" in fact.columns:
            report["inconsistent_stay_restriction_rows"] = fact.filter(
                "stay_restriction_inconsistent"
            ).count()
        report["passed"] = all(
            [
                report["meets_one_million_requirement"],
                duplicate_fact_keys == 0,
                orphan_listings == 0,
                orphan_dates == 0,
                invalid_flags == 0,
                review_checks.get("duplicate_review_fact_keys", 0) == 0,
                review_checks.get("orphan_review_listing_keys", 0) == 0,
                review_checks.get("orphan_review_date_keys", 0) == 0,
            ]
        )
        (root / "validation_report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        if not report["passed"]:
            raise SystemExit(1)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

