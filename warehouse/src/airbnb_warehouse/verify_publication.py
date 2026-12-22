"""Check the complete RDS release without scanning calendar-based dashboard views."""

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path

import pyarrow.dataset as ds
import pymysql

from airbnb_warehouse.load_mysql import DASHBOARD_TABLES, TABLE_ORDER
from airbnb_warehouse.schema_sql import schema_name
from airbnb_warehouse.verify_mysql import HOST_ANALYTICS_VIEWS, VIEWS, require_equal


PUBLIC_VIEWS = (
    *VIEWS,
    "vw_listing_market_by_borough_room",
    "vw_listing_catalog",
    *HOST_ANALYTICS_VIEWS,
    "vw_listing_details",
    "vw_neighborhood_kpis_fast",
)

_BENCHMARK_SQL = Path(__file__).resolve().parents[2] / "sql" / "streamlit_listing_benchmark.sql"
_REFERENCE_SNAPSHOT = "Source RDS airbnb_nyc (Inside Airbnb NYC 2026-09-14)"
_BENCHMARK_EXPECTED = {
    10452: {
        "ListingPrice": Decimal("68.84"),
        "ComparableListings": 463,
        "TotalComparableListings": 689,
        "AvgComparablePrice": Decimal("145.70"),
        "MedianComparablePrice": Decimal("98.43"),
        "PriceDifferencePercentage": Decimal("-30.06"),
        "PricePosition": "Below Market Benchmark",
        "AvgComparableOccupancy": Decimal("61.31"),
        "AvgComparableRevenue": Decimal("17898.64"),
    },
    2539: {
        "ComparableListings": 15,
        "PricePosition": "Insufficient Comparables",
        "PriceDifferencePercentage": None,
    },
}


def _counts(cursor, query: str) -> tuple[int, ...]:
    cursor.execute(query)
    return tuple(map(int, cursor.fetchone()))


def _check_host_analytics_benchmarks(cursor) -> dict[str, dict[str, object]]:
    query = _BENCHMARK_SQL.read_text(encoding="utf-8").replace(":listing_id", "%(listing_id)s")
    result = {}
    for listing_id, expected in _BENCHMARK_EXPECTED.items():
        cursor.execute(query, {"listing_id": listing_id})
        rows = cursor.fetchall()
        require_equal(f"benchmark result count for {listing_id}", len(rows), 1)
        row = dict(zip((column[0] for column in cursor.description), rows[0], strict=True))
        require_equal("benchmark listing ID", row["listing_id"], listing_id)
        for field, expected_value in expected.items():
            require_equal(f"listing {listing_id} {field}", row[field], expected_value)
        result[str(listing_id)] = {
            field: str(row[field]) if isinstance(row[field], Decimal) else row[field]
            for field in expected
        }
    return result


def verify_publication(connection, warehouse: Path, schema: str) -> dict:
    """Validate the selected serving schema against a passing local build.

    The caller supplies the established TLS connection with permission to read
    the tables and views. This function only reads from MySQL and does not close
    that connection.
    """
    metrics = json.loads((warehouse / "pipeline_metrics.json").read_text(encoding="utf-8"))
    qa = json.loads((warehouse / "validation_report.json").read_text(encoding="utf-8"))
    if qa.get("passed") is not True:
        raise ValueError("Warehouse validation must pass before verifying MySQL.")

    expected = metrics["row_counts"]
    is_reference_snapshot = metrics["source_snapshot"] == _REFERENCE_SNAPSHOT
    require_equal("local warehouse tables", set(expected), set(TABLE_ORDER))
    listings = ds.dataset(warehouse / "dim_listing", format="parquet")
    metadata = ds.dataset(warehouse / "dim_listing_metadata", format="parquet")
    priced = listings.count_rows(filter=ds.field("listed_nightly_price").is_valid())
    detail_columns = ("description", "listing_url", "picture_url")
    detail_counts = tuple(metadata.count_rows(filter=ds.field(field).is_valid()) for field in detail_columns)
    expected_supplemental = {
        table: ds.dataset(warehouse / table, format="parquet").count_rows()
        for table in DASHBOARD_TABLES
    }

    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        require_equal("connected warehouse schema", cursor.fetchone()[0], schema)
        cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        status = cursor.fetchone()
        if not status or not status[1]:
            raise ValueError("Expected the verification connection to use TLS.")
        cipher = status[1]

        view_columns = {}
        for view in PUBLIC_VIEWS:
            cursor.execute(f"SELECT * FROM `{view}` LIMIT 0")
            view_columns[view] = [column[0] for column in cursor.description]

        table_counts = {
            table: _counts(cursor, f"SELECT COUNT(*) FROM `{table}`")[0]
            for table in TABLE_ORDER if not table.startswith("fact_")
        }
        availability, available, unavailable, flagged, invalid_flags = _counts(
            cursor,
            "SELECT COUNT(*), COALESCE(SUM(available_flag), 0), "
            "COALESCE(SUM(unavailable_or_blocked_flag), 0), "
            "COALESCE(SUM(stay_restriction_inconsistent), 0), "
            "COALESCE(SUM(available_flag = unavailable_or_blocked_flag), 0) "
            "FROM fact_availability",
        )
        review_facts, reviews = _counts(
            cursor, "SELECT COUNT(*), COALESCE(SUM(review_count), 0) FROM fact_review_daily"
        )
        table_counts.update(fact_availability=availability, fact_review_daily=review_facts)
        require_equal("warehouse table counts", table_counts, expected)
        require_equal("available listing-nights", available, qa["available_listing_nights"])
        require_equal("unavailable listing-nights", unavailable, qa["unavailable_listing_nights"])
        require_equal("inconsistent stay restrictions", flagged, qa["inconsistent_stay_restriction_rows"])
        unclassified = availability - available - unavailable
        require_equal("unclassified listing-nights", unclassified, qa["unclassified_listing_nights"])
        require_equal("invalid inverse availability flags", invalid_flags, qa["invalid_inverse_availability_flags"])
        require_equal("reviews represented by the review fact", reviews, qa["curated_review_rows"])

        supplemental = {
            table: _counts(cursor, f"SELECT COUNT(*) FROM `{table}`")[0]
            for table in DASHBOARD_TABLES
        }
        require_equal("supplemental table counts", supplemental, expected_supplemental)
        fast_rows, fast_nights = _counts(
            cursor,
            "SELECT COUNT(*), COALESCE(SUM(listing_nights), 0) FROM vw_neighborhood_kpis_fast",
        )
        require_equal("fast view listing-nights", fast_nights, qa["fact_availability_rows"])

        catalog_total, catalog_distinct, catalog_priced = _counts(
            cursor,
            "SELECT COUNT(*), COUNT(DISTINCT listing_id), COUNT(listed_nightly_price) "
            "FROM vw_listing_catalog",
        )
        require_equal(
            "catalog coverage", (catalog_total, catalog_distinct, catalog_priced),
            (expected["dim_listing"], expected["dim_listing"], priced),
        )
        details_total, details_distinct, *details_nonnull = _counts(
            cursor,
            "SELECT COUNT(*), COUNT(DISTINCT listing_id), COUNT(description), "
            "COUNT(listing_url), COUNT(picture_url) FROM vw_listing_details",
        )
        require_equal(
            "listing details coverage", (details_total, details_distinct, *details_nonnull),
            (expected["dim_listing"], expected["dim_listing"], *detail_counts),
        )

        host_analytics_counts = {
            view: _counts(cursor, f"SELECT COUNT(*) FROM `{view}`")[0]
            for view in HOST_ANALYTICS_VIEWS
        }
        if is_reference_snapshot:
            require_equal("Host analytics view counts", host_analytics_counts, dict(zip(HOST_ANALYTICS_VIEWS, (4, 2, 8), strict=True)))
        benchmarks = _check_host_analytics_benchmarks(cursor) if is_reference_snapshot else {}

    return {
        "passed": True,
        "schema": schema,
        "tls_cipher": cipher,
        "source_snapshot": metrics["source_snapshot"],
        "table_rows": table_counts,
        "supplemental_table_rows": supplemental,
        "available_listing_nights": available,
        "unavailable_listing_nights": unavailable,
        "unclassified_listing_nights": unclassified,
        "inconsistent_stay_restriction_rows": flagged,
        "invalid_inverse_availability_flags": invalid_flags,
        "reviews_represented": reviews,
        "fast_neighborhood_listing_nights": fast_nights,
        "catalog": {
            "total": catalog_total,
            "distinct_listing_ids": catalog_distinct,
            "priced": catalog_priced,
            "unpriced": catalog_total - catalog_priced,
        },
        "listing_details": {
            "total": details_total,
            "distinct_listing_ids": details_distinct,
            **dict(zip(detail_columns, details_nonnull, strict=True)),
        },
        "host_analytics_benchmarks": benchmarks,
        "dashboard_view_columns": view_columns,
        "dashboard_view_rows": {
            **host_analytics_counts,
            "vw_neighborhood_kpis_fast": fast_rows,
            "vw_listing_catalog": catalog_total,
            "vw_listing_details": details_total,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", required=True, type=Path)
    parser.add_argument("--schema", required=True, type=schema_name)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--host", default=os.environ.get("AIRBNB_RDS_HOST"))
    parser.add_argument("--ca", default=os.environ.get("AIRBNB_RDS_CA"))
    parser.add_argument("--user", default=os.environ.get("AIRBNB_DW_USER"))
    args = parser.parse_args()
    password = os.environ.get("AIRBNB_DW_PASSWORD")
    if not all((args.host, args.ca, args.user, password)):
        parser.error("Provide the host, CA bundle, verification login, and password environment variable.")

    with pymysql.connect(
        host=args.host, user=args.user, password=password, database=args.schema,
        ssl_ca=args.ca, ssl_verify_cert=True, ssl_verify_identity=True,
        connect_timeout=10, read_timeout=180, autocommit=True,
    ) as connection:
        report = verify_publication(connection, args.warehouse, args.schema)

    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {args.schema}. Report saved to {args.output}.")


if __name__ == "__main__":
    main()
