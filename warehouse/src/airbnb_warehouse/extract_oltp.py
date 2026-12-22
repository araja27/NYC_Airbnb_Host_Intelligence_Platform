"""Read the source MySQL tables through Spark JDBC and stage them as Parquet."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from pyspark.sql import SparkSession


SOURCE_TABLES = (
    "hosts", "listings", "amenities", "listing_amenities", "calendar", "reviews",
)
HOST_ANALYTICS = (
    "vw_host_portfolio", "vw_superhost_performance", "vw_amenity_price_analysis",
)
LARGE_TABLES = {"listing_amenities", "calendar", "reviews"}


def listing_predicates(listing_keys: list[int], step: int) -> list[str]:
    """Split an indexed listing ID into nonoverlapping ranges of similar size."""
    cuts = listing_keys[step::step]
    if not cuts:
        return ["1 = 1"]
    intervals = [f"`listing_id` < {cuts[0]}"]
    intervals.extend(
        f"`listing_id` >= {low} AND `listing_id` < {high}"
        for low, high in zip(cuts, cuts[1:])
    )
    intervals.append(f"`listing_id` >= {cuts[-1]}")
    return intervals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging-root", required=True, help="New local or hdfs:// directory")
    parser.add_argument("--audit", required=True, type=Path, help="Local path for extraction counts")
    parser.add_argument("--master", default="local[2]")
    parser.add_argument("--fetch-size", type=int, default=2000)
    parser.add_argument("--listings-per-partition", type=int, default=750)
    parser.add_argument("--read-connections", type=int, choices=(1, 2), default=1)
    parser.add_argument("--include-host-views", action="store_true")
    args = parser.parse_args()
    if args.fetch_size < 1 or args.listings_per_partition < 1:
        parser.error("Fetch size and listings per partition must be positive.")
    if args.audit.exists():
        parser.error("The audit file already exists. Use a new path for each extract.")

    url, user, password = (
        os.environ.get("AIRBNB_OLTP_JDBC_URL"),
        os.environ.get("AIRBNB_OLTP_USER"),
        os.environ.get("AIRBNB_OLTP_PASSWORD"),
    )
    if not url or not user or not password:
        parser.error("Set AIRBNB_OLTP_JDBC_URL, AIRBNB_OLTP_USER and AIRBNB_OLTP_PASSWORD.")
    if "sslMode=VERIFY_IDENTITY" not in url or "useCursorFetch=true" not in url:
        parser.error("Use Connector/J sslMode=VERIFY_IDENTITY and useCursorFetch=true.")
    properties = {
        "user": user,
        "password": password,
        "driver": "com.mysql.cj.jdbc.Driver",
        "fetchsize": str(args.fetch_size),
    }
    spark = SparkSession.builder.master(args.master).appName("airbnb-extract-oltp").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        jvm = spark.sparkContext._jvm
        hadoop_config = spark.sparkContext._jsc.hadoopConfiguration()
        root = args.staging_root.rstrip("/")
        path = jvm.org.apache.hadoop.fs.Path(root)
        if path.getFileSystem(hadoop_config).exists(path):
            raise FileExistsError("Choose an unused staging directory to preserve prior extracts.")

        # Limit the initial read to five rows before starting the full extract.
        sample = spark.read.jdbc(
            url, "(SELECT listing_id FROM listings LIMIT 5) AS probe", properties=properties
        ).collect()
        if not sample:
            raise ValueError("The upstream listing sample was empty.")
        print(f"Read {len(sample)} listing IDs over verified JDBC TLS.", flush=True)

        counts = {}
        predicates = []
        tables = SOURCE_TABLES + (HOST_ANALYTICS if args.include_host_views else ())
        for table in tables:
            dest = f"{root}/{table}"
            print(f"Extracting {table}", flush=True)
            if table in LARGE_TABLES:
                for start in range(0, len(predicates), args.read_connections):
                    # Write each small group before opening its replacement
                    # readers, even when Spark is running on a cluster.
                    batch = predicates[start : start + args.read_connections]
                    frame = spark.read.jdbc(url, table, predicates=batch, properties=properties)
                    mode = "errorifexists" if start == 0 else "append"
                    frame.write.mode(mode).parquet(dest)
            else:
                spark.read.jdbc(url, table, properties=properties).write.mode("errorifexists").parquet(dest)
            landed = spark.read.parquet(dest)
            counts[table] = landed.count()
            if table == "listings":
                # Pull only the ~30,000 IDs that define our calendar read ranges.
                ids = [int(row.listing_id) for row in landed.select("listing_id").orderBy("listing_id").collect()]
                predicates = listing_predicates(ids, args.listings_per_partition)
            print(f"Staged {counts[table]:,} rows from {table}", flush=True)

        report = {
            "source": "the source RDS MySQL airbnb_nyc via Spark JDBC",
            "staging_root": root,
            "storage_scheme": path.getFileSystem(hadoop_config).getUri().getScheme(),
            "format": "Parquet",
            "jdbc_connections_per_batch": args.read_connections,
            "row_counts": counts,
        }
        args.audit.parent.mkdir(parents=True, exist_ok=True)
        args.audit.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
