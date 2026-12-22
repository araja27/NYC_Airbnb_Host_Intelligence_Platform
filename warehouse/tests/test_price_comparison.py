"""Check the actual SQL view on a local MySQL test server."""

import os
import statistics
import uuid
from decimal import Decimal
from pathlib import Path

import pymysql
import pytest


def test_price_comparison_uses_only_other_priced_listings():
    socket = os.getenv("AIRBNB_TEST_MYSQL_SOCKET")
    if not socket:
        pytest.skip("Set AIRBNB_TEST_MYSQL_SOCKET to a disposable local MySQL server.")

    root = Path(__file__).resolve().parents[1]
    schema = f"airbnb_test_{uuid.uuid4().hex}"
    groups = {
        1: [*range(1, 31), 10000, None],
        2: [*range(1, 30), 10000, None, None],
        3: [*range(1, 31), 30, 10000],
    }
    with pymysql.connect(user="root", unix_socket=socket, autocommit=True) as conn:
        with conn.cursor() as cur:
            try:
                for file in ("mysql_star_schema.sql", "analytics_views.sql"):
                    statements = (root / "sql" / file).read_text().replace("airbnb_dw", schema)
                    for statement in statements.split(";"):
                        if statement.strip():
                            cur.execute(statement)
                cur.executemany(
                    "INSERT INTO dim_neighborhood VALUES (%s, 'Brooklyn', %s)",
                    [(key, f"Neighborhood {key}") for key in groups],
                )
                cur.executemany(
                    """INSERT INTO dim_listing
                       (listing_key, listing_id, neighborhood_key, room_type, listed_nightly_price)
                       VALUES (%s,%s,%s,'Private room',%s)""",
                    [
                        (group * 100 + idx, group * 100 + idx, group, price)
                        for group, prices in groups.items()
                        for idx, price in enumerate(prices)
                    ],
                )
                cur.execute(
                    """SELECT listing_key, comparable_peer_count, comparable_median_price,
                              price_gap, price_position FROM vw_listing_price_comparison"""
                )
                rows = {row[0]: row[1:] for row in cur.fetchall()}
                for group, prices in groups.items():
                    for idx, price in enumerate(prices):
                        key = group * 100 + idx
                        if price is None:
                            assert key not in rows
                            continue
                        peers = [Decimal(p) for i, p in enumerate(prices) if i != idx and p is not None]
                        count, median, gap, position = rows[key]
                        assert count == len(peers)
                        if len(peers) < 30:
                            assert (median, gap, position) == (None, None, "insufficient_priced_peers")
                        else:
                            expected = statistics.median(peers)
                            assert median == expected
                            assert gap == Decimal(price) - expected
                assert rows[130][3] == "above_peer_median_range"
                assert rows[100][3] == "below_peer_median_range"
            finally:
                cur.execute(f"DROP DATABASE IF EXISTS {schema}")
