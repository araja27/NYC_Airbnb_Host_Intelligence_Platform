"""Summarize validated warehouse Parquet for the neighborhood dashboard."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def build_summary(
    availability: DataFrame,
    listings: DataFrame,
    neighborhoods: DataFrame,
    dates: DataFrame,
) -> DataFrame:
    """Keep the counts and sums needed for the SQL view's averages."""
    nights = (
        availability.select(
            "listing_key", "date_key", "nightly_price_proxy",
            "estimated_revenue_upper_bound",
            F.col("unavailable_or_blocked_flag").cast("long").alias("unavailable_flag"),
        )
        .join(listings.select("listing_key", "neighborhood_key"), "listing_key")
        .join(neighborhoods.select("neighborhood_key"), "neighborhood_key")
        .join(dates.select("date_key", "calendar_year", "calendar_month"), "date_key")
    )
    return nights.groupBy("neighborhood_key", "calendar_year", "calendar_month").agg(
        F.count("*").alias("listing_nights"),
        F.countDistinct("listing_key").alias("active_listings"),
        F.sum("nightly_price_proxy").alias("nightly_price_sum"),
        F.count("nightly_price_proxy").alias("priced_nights"),
        F.coalesce(F.sum("unavailable_flag"), F.lit(0)).alias("unavailable_or_blocked_nights"),
        F.count("unavailable_flag").alias("classified_nights"),
        F.sum("estimated_revenue_upper_bound").alias("estimated_revenue_upper_bound_sum"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--master", default="local[2]")
    args = parser.parse_args()

    warehouse = args.warehouse.resolve()
    output = args.output or warehouse / "neighborhood_monthly_summary"
    validation = json.loads((warehouse / "validation_report.json").read_text(encoding="utf-8"))
    if not validation["passed"]:
        raise ValueError("Validate the warehouse before building its neighborhood summary.")
    if output.exists():
        raise FileExistsError(f"Choose a new output path. This path already exists: {output}")

    spark = (
        SparkSession.builder.master(args.master)
        .appName("airbnb-neighborhood-month-summary")
        .config("spark.sql.shuffle.partitions", "16")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    try:
        summary = build_summary(
            spark.read.parquet(str(warehouse / "fact_availability")),
            spark.read.parquet(str(warehouse / "dim_listing")),
            spark.read.parquet(str(warehouse / "dim_neighborhood")),
            spark.read.parquet(str(warehouse / "dim_date")),
        ).cache()
        totals = summary.agg(
            F.count("*").alias("summary_rows"),
            F.sum("listing_nights").alias("listing_nights"),
            F.sum("priced_nights").alias("priced_nights"),
            F.sum("classified_nights").alias("classified_nights"),
            F.sum("unavailable_or_blocked_nights").alias("unavailable_or_blocked_nights"),
        ).first().asDict()
        if not totals["summary_rows"]:
            raise ValueError("The neighborhood summary is empty.")

        # The existing SQL view omits nights without a matching neighborhood key.
        dropped = validation["fact_availability_rows"] - totals["listing_nights"]
        dropped_unavailable = (
            validation["unavailable_listing_nights"] - totals["unavailable_or_blocked_nights"]
        )
        if not 0 <= dropped_unavailable <= dropped:
            raise ValueError("Neighborhood totals disagree with the validated calendar counts.")

        summary.coalesce(1).write.parquet(str(output.resolve()))
        totals["listing_nights_excluded_by_dimension_joins"] = dropped
        totals["output"] = str(output.resolve())
        print(json.dumps(totals, indent=2))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
