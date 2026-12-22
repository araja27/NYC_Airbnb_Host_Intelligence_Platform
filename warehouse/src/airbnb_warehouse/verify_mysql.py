"""Check that MySQL has the same totals as the local Spark reports."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import pymysql

from airbnb_warehouse.schema_sql import schema_name


VIEWS = (
    "vw_neighborhood_kpis",
    "vw_listing_price_comparison",
    "vw_host_concentration",
    "vw_monthly_price_occupancy",
    "vw_monthly_review_activity",
)
PRICE_VIEW = "vw_listing_price_comparison"
MARKET_VIEW = "vw_listing_market_by_borough_room"
HOST_ANALYTICS_VIEWS = (
    "vw_host_portfolio",
    "vw_superhost_performance",
    "vw_amenity_price_analysis",
)
DIMENSIONS_AND_REVIEWS = (
    "dim_date",
    "dim_host",
    "dim_listing",
    "dim_neighborhood",
    "fact_review_daily",
)


def require_equal(label: str, actual: object, expected: object) -> None:
    if actual != expected:
        raise ValueError(f"{label} mismatch. Expected {expected!r}, got {actual!r}.")


def check_current_views(cursor: pymysql.cursors.Cursor, listing_count: int) -> dict[str, int]:
    """Check the new market totals and the median benchmark's peer rule."""
    cursor.execute(
        "SELECT COUNT(*), COALESCE(SUM(listing_count), 0), "
        "COALESCE(SUM(priced_listing_count), 0) FROM vw_listing_market_by_borough_room"
    )
    market_groups, market_listings, priced_listings = map(int, cursor.fetchone())
    require_equal("market view listings", market_listings, listing_count)

    cursor.execute(
        "SELECT COUNT(*), COUNT(CASE WHEN comparable_peer_count IS NULL "
        "OR comparable_peer_count < 0 "
        "OR (comparable_peer_count >= 30 AND comparable_median_price IS NULL) "
        "OR (comparable_peer_count < 30 AND comparable_median_price IS NOT NULL) "
        "THEN 1 END) FROM vw_listing_price_comparison"
    )
    price_rows, invalid_benchmarks = map(int, cursor.fetchone())
    require_equal("price view listings", price_rows, priced_listings)
    require_equal("price benchmarks violating the peer rule", invalid_benchmarks, 0)
    return {PRICE_VIEW: price_rows, MARKET_VIEW: market_groups}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--ca", type=Path, required=True)
    parser.add_argument("--user", default=os.getenv("AIRBNB_DW_USER"))
    parser.add_argument("--schema", type=schema_name, default="airbnb_dw", help="MySQL database to verify")
    parser.add_argument("--warehouse", type=Path, default=Path("data/warehouse/v2"))
    parser.add_argument(
        "--current-views", action="store_true",
        help="Require the market summary and the median pricing benchmark",
    )
    parser.add_argument(
        "--host_analytics-views", action="store_true",
        help="Require the detailed ratings and the three adapted source views",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    password = os.getenv("AIRBNB_DW_PASSWORD")
    if not args.user or password is None:
        parser.error("Supply a user and set AIRBNB_DW_PASSWORD in the environment.")
    metrics = json.loads((args.warehouse / "pipeline_metrics.json").read_text())
    qa = json.loads((args.warehouse / "validation_report.json").read_text())
    if not qa["passed"]:
        raise ValueError("The local Spark validation report must pass first.")

    with pymysql.connect(
        host=args.host,
        database=args.schema,
        user=args.user,
        password=password,
        ssl_ca=str(args.ca),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        connect_timeout=10,
        read_timeout=1800,
        autocommit=True,
    ) as connection, connection.cursor() as cursor:
        table_counts = {}
        for table in DIMENSIONS_AND_REVIEWS:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            table_counts[table] = cursor.fetchone()[0]
        cursor.execute(
            "SELECT COUNT(*), SUM(available_flag), SUM(unavailable_or_blocked_flag), "
            "SUM(stay_restriction_inconsistent) FROM fact_availability"
        )
        calendar_rows, available, unavailable, flagged = map(int, cursor.fetchone())
        table_counts["fact_availability"] = calendar_rows
        require_equal("table counts", table_counts, metrics["row_counts"])
        require_equal("available nights", available, qa["available_listing_nights"])
        require_equal("unavailable nights", unavailable, qa["unavailable_listing_nights"])
        require_equal("flagged restrictions", flagged, qa["inconsistent_stay_restriction_rows"])

        cursor.execute("SELECT COUNT(*), SUM(listing_nights) FROM vw_neighborhood_kpis")
        neighborhood_rows, neighborhood_nights = map(int, cursor.fetchone())
        require_equal("neighborhood view nights", neighborhood_nights, qa["fact_availability_rows"])
        cursor.execute("SELECT COUNT(*), SUM(review_count) FROM vw_monthly_review_activity")
        review_view_rows, reviews = map(int, cursor.fetchone())
        require_equal("review activity view", reviews, qa["curated_review_rows"])

        view_counts = {
            "vw_neighborhood_kpis": neighborhood_rows,
            "vw_monthly_review_activity": review_view_rows,
        }
        if args.current_views:
            view_counts.update(check_current_views(cursor, table_counts["dim_listing"]))
        views = VIEWS
        if args.host_analytics_views:
            cursor.execute("SELECT COUNT(*) FROM dim_listing_rating")
            require_equal("detailed rating rows", cursor.fetchone()[0], table_counts["dim_listing"])
            views += HOST_ANALYTICS_VIEWS
        for view in views:
            if view not in view_counts:
                cursor.execute(f"SELECT COUNT(*) FROM {view}")
                view_counts[view] = cursor.fetchone()[0]
        if not all(view_counts.values()):
            raise ValueError(f"Expected each dashboard view to return rows: {view_counts}")
        cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        cipher = cursor.fetchone()[1]
        if not cipher:
            raise ValueError("Expected the verification connection to use TLS.")

    report = {
        "passed": True,
        "schema": args.schema,
        "tls_cipher": cipher,
        "source_snapshot": metrics["source_snapshot"],
        "table_rows": table_counts,
        "available_listing_nights": available,
        "unavailable_listing_nights": unavailable,
        "inconsistent_stay_restriction_rows": flagged,
        "reviews_represented": reviews,
        "dashboard_view_rows": view_counts,
    }
    rendered = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
