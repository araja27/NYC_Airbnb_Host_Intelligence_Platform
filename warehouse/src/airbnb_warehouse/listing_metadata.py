"""Keep listing descriptions and URLs from the staged JDBC snapshot."""

import argparse
from pathlib import Path

from pyspark.sql import functions as F

from airbnb_warehouse.pipeline import create_spark
from airbnb_warehouse.transforms import require_columns


FIELDS = ("description", "listing_url", "picture_url")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings", required=True, help="Staged JDBC listings Parquet path or HDFS URI")
    parser.add_argument("--warehouse", required=True, type=Path, help="Warehouse built from the same snapshot")
    parser.add_argument("--master", default="local[2]")
    args = parser.parse_args()

    spark = create_spark(args.master, shuffle_partitions=8)
    spark.sparkContext.setLogLevel("WARN")
    try:
        listings = spark.read.parquet(args.listings)
        require_columns(listings, ("listing_id", *FIELDS), "staged listings")
        metadata = listings.select(F.col("listing_id").cast("long").alias("listing_key"), *FIELDS)
        source_keys = metadata.select("listing_key")
        warehouse_keys = spark.read.parquet(str(args.warehouse / "dim_listing")).select("listing_key")
        # Comparing both ways also catches duplicate or missing metadata rows.
        if source_keys.exceptAll(warehouse_keys).take(1) or warehouse_keys.exceptAll(source_keys).take(1):
            raise ValueError("The staged metadata rows do not match the warehouse listing keys.")
        metadata.write.mode("errorifexists").parquet(str(args.warehouse / "dim_listing_metadata"))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
