"""Build the dashboard CSVs from the warehouse's Parquet tables."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--warehouse", default="data/warehouse")
    parser.add_argument("--output", default="data/warehouse/insights")
    parser.add_argument("--master", default="local[*]")
    return parser.parse_args()


def write_single_csv(frame: DataFrame, output: Path) -> None:
    """Save one CSV per chart so teammates can open it directly."""

    temporary = output.with_name(f".{output.name}.spark")
    if temporary.exists():
        shutil.rmtree(temporary)
    frame.coalesce(1).write.mode("overwrite").option("header", True).csv(str(temporary))
    part = next(temporary.glob("part-*.csv"))
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(part), output)
    shutil.rmtree(temporary)


def main() -> None:
    args = parse_args()
    root = Path(args.warehouse).resolve()
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)

    spark = SparkSession.builder.appName("airbnb-business-insights").master(args.master).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        listing = spark.read.parquet(str(root / "dim_listing"))
        neighborhood = spark.read.parquet(str(root / "dim_neighborhood"))
        date = spark.read.parquet(str(root / "dim_date"))
        availability = spark.read.parquet(str(root / "fact_availability")).drop(
            "calendar_year", "calendar_month"
        )

        listing_geo = listing.join(neighborhood, "neighborhood_key", "left").cache()

        borough_listing = (
            listing_geo.groupBy("borough")
            .agg(
                F.count("listing_key").alias("listing_count"),
                F.round(F.avg("listed_nightly_price"), 2).alias("average_listed_price"),
                F.round(F.avg("review_scores_rating"), 3).alias("average_review_rating"),
            )
            .orderBy(F.desc("listing_count"))
        )

        occupancy_by_borough = (
            availability.join(
                listing_geo.select("listing_key", "borough"), "listing_key", "inner"
            )
            .groupBy("borough")
            .agg(
                F.count("*").alias("listing_nights"),
                F.countDistinct("listing_key").alias("listing_count"),
                F.round(
                    F.avg(F.col("unavailable_or_blocked_flag").cast("double")), 4
                ).alias("estimated_occupancy_proxy"),
                F.round(F.avg("nightly_price_proxy"), 2).alias("average_price_proxy"),
            )
            .orderBy(F.desc("estimated_occupancy_proxy"))
        )

        # Count usable prices separately so missing prices cannot qualify a group.
        neighborhood_price = (
            listing_geo.groupBy("borough", "neighborhood", "room_type")
            .agg(
                F.count("listing_key").alias("listing_count"),
                F.count("listed_nightly_price").alias("priced_listing_count"),
                F.round(F.avg("listed_nightly_price"), 2).alias("average_listed_price"),
                F.round(F.median("listed_nightly_price"), 2).alias("median_listed_price"),
            )
            .filter(F.col("priced_listing_count") >= 31)
            .orderBy(F.desc("median_listed_price"), "borough", "neighborhood", "room_type")
        )

        observed_host_counts = listing.groupBy("host_key").agg(
            F.count("listing_key").alias("observed_listing_count")
        )
        host_concentration = (
            listing_geo.join(observed_host_counts, "host_key")
            .groupBy("borough")
            .agg(
                F.count("listing_key").alias("listing_count"),
                F.countDistinct("host_key").alias("host_count"),
                F.round(
                    F.avg((F.col("observed_listing_count") > 1).cast("double")), 4
                ).alias("multi_listing_host_listing_share"),
            )
            .orderBy(F.desc("multi_listing_host_listing_share"))
        )

        monthly = (
            availability.join(date.select("date_key", "calendar_year", "calendar_month"), "date_key")
            .groupBy("calendar_year", "calendar_month")
            .agg(
                F.round(
                    F.avg(F.col("unavailable_or_blocked_flag").cast("double")), 4
                ).alias("estimated_occupancy_proxy"),
                F.round(F.avg("nightly_price_proxy"), 2).alias("average_price_proxy"),
            )
            .orderBy("calendar_year", "calendar_month")
        )

        outputs = {
            "borough_listing_metrics.csv": borough_listing,
            "borough_occupancy_proxy.csv": occupancy_by_borough,
            "neighborhood_room_price_metrics.csv": neighborhood_price,
            "host_concentration.csv": host_concentration,
            "monthly_metrics.csv": monthly,
        }
        for filename, frame in outputs.items():
            write_single_csv(frame, output / filename)

        borough_rows = [row.asDict(recursive=True) for row in occupancy_by_borough.collect()]
        summary = {
            "method_warning": (
                "Estimated occupancy proxy equals the share of calendar dates marked unavailable; "
                "host-blocked dates cannot be separated from bookings."
            ),
            "borough_occupancy_proxy": borough_rows,
            "highest_proxy_borough": borough_rows[0] if borough_rows else None,
            "lowest_proxy_borough": borough_rows[-1] if borough_rows else None,
        }
        (output / "insights_summary.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(summary, indent=2, sort_keys=True, default=str))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()

