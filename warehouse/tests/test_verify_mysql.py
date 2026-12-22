import argparse
import sqlite3

import pytest

from airbnb_warehouse.schema_sql import render_sql
from airbnb_warehouse.verify_mysql import check_current_views


def test_new_database_sql_uses_only_the_selected_schema():
    tables = render_sql("tables", "airbnb_dw_candidate")
    views = render_sql("views", "airbnb_dw_candidate")

    assert tables.startswith("CREATE DATABASE `airbnb_dw_candidate`\n")
    assert "USE `airbnb_dw_candidate`;" in tables
    assert views.startswith("USE `airbnb_dw_candidate`;\n")
    assert "USE airbnb_dw;" not in tables + views
    with pytest.raises(argparse.ArgumentTypeError):
        render_sql("tables", "candidate`; DROP DATABASE airbnb_dw;")


def test_current_views_require_reconciled_counts_and_the_peer_rule():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE vw_listing_market_by_borough_room (listing_count, priced_listing_count);
            INSERT INTO vw_listing_market_by_borough_room VALUES (3, 2);
            CREATE TABLE vw_listing_price_comparison (comparable_peer_count, comparable_median_price);
            INSERT INTO vw_listing_price_comparison VALUES (30, 100.5), (29, NULL);
        """)
        cursor = db.cursor()
        assert check_current_views(cursor, 3) == {
            "vw_listing_price_comparison": 2,
            "vw_listing_market_by_borough_room": 1,
        }
        with pytest.raises(ValueError, match="market view listings"):
            check_current_views(cursor, 4)

        db.execute("UPDATE vw_listing_price_comparison SET comparable_median_price = NULL")
        with pytest.raises(ValueError, match="violating the peer rule"):
            check_current_views(cursor, 3)
