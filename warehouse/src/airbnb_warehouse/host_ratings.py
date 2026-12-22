"""Keep the source detailed listing ratings alongside a validated warehouse."""

import argparse
from pathlib import Path

from pyspark.sql import functions as F

from airbnb_warehouse.pipeline import create_spark
from airbnb_warehouse.transforms import require_columns


RATINGS = (
    "review_scores_accuracy",
    "review_scores_cleanliness",
    "review_scores_checkin",
    "review_scores_communication",
    "review_scores_location",
    "review_scores_value",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings", required=True, help="Staged JDBC listings Parquet path or HDFS URI")
    parser.add_argument("--warehouse", required=True, type=Path, help="Warehouse that used this staged snapshot")
    parser.add_argument("--master", default="local[2]")
    args = parser.parse_args()

    spark = create_spark(args.master, shuffle_partitions=8)
    spark.sparkContext.setLogLevel("WARN")
    try:
        listings = spark.read.parquet(args.listings)
        require_columns(listings, ("listing_id", *RATINGS), "staged listings")
        details = listings.select(
            F.col("listing_id").cast("long").alias("listing_key"),
            *(F.col(rating).cast("decimal(4,2)") for rating in RATINGS),
        )
        rating_keys = details.select("listing_key")
        listing_keys = spark.read.parquet(str(args.warehouse / "dim_listing")).select("listing_key")
        # Compare keys in both directions. This also detects duplicate rating rows.
        if rating_keys.exceptAll(listing_keys).take(1) or listing_keys.exceptAll(rating_keys).take(1):
            raise ValueError("The staged rating rows do not match the warehouse listing keys.")
        details.write.mode("errorifexists").parquet(str(args.warehouse / "dim_listing_rating"))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
