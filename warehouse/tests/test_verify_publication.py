from decimal import Decimal
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pyarrow.parquet as pq
import pyarrow as pa
import pytest

from airbnb_warehouse.load_mysql import DASHBOARD_TABLES, TABLE_ORDER
from airbnb_warehouse.verify_mysql import HOST_ANALYTICS_VIEWS
from airbnb_warehouse.verify_publication import PUBLIC_VIEWS, verify_publication


@pytest.fixture
def publication(tmp_path):
    counts = dict.fromkeys(TABLE_ORDER, 2)
    (tmp_path / "pipeline_metrics.json").write_text(json.dumps({
        "row_counts": counts, "source_snapshot": "Source RDS airbnb_nyc (Inside Airbnb NYC 2026-09-14)",
    }))
    (tmp_path / "validation_report.json").write_text(json.dumps({
        "passed": True,
        "available_listing_nights": 1,
        "unavailable_listing_nights": 1,
        "unclassified_listing_nights": 0,
        "inconsistent_stay_restriction_rows": 1,
        "invalid_inverse_availability_flags": 0,
        "curated_review_rows": 3,
        "fact_availability_rows": 2,
    }))
    pq.write_table(pa.table({"listed_nightly_price": [10, None]}), tmp_path / "dim_listing")
    supplemental = {
        "dim_listing_metadata": {
            "description": ["a description", None],
            "listing_url": ["one", "two"],
            "picture_url": ["one", None],
        },
        "dim_listing_rating": {"listing_id": [1, 2]},
        "neighborhood_monthly_summary": {"listing_nights": [2]},
    }
    for name, data in supplemental.items():
        pq.write_table(pa.table(data), tmp_path / name)
    return SimpleNamespace(path=tmp_path, counts=counts)


def _mock_reference_database(publication, reviews=3):
    cursor = MagicMock()
    connection = MagicMock()
    connection.cursor.return_value.__enter__.return_value = cursor
    checked_views = []
    supplemental_counts = dict(zip(DASHBOARD_TABLES, (2, 2, 1), strict=True))
    host_analytics_counts = dict(zip(HOST_ANALYTICS_VIEWS, (4, 2, 8), strict=True))

    def execute(query, params=None):
        if query == "SELECT DATABASE()":
            cursor.fetchone.return_value = ("candidate",)
        elif query.startswith("SHOW SESSION STATUS"):
            cursor.fetchone.return_value = ("Ssl_cipher", "TLS_AES_256_GCM_SHA384")
        elif query.endswith(" LIMIT 0"):
            checked_views.append(query.split("`")[1])
            cursor.description = [("column_name",)]
        elif query.startswith("SELECT COUNT(*) FROM "):
            name = query.split("`")[1]
            counts = publication.counts | supplemental_counts | host_analytics_counts
            cursor.fetchone.return_value = (counts[name],)
        elif query.endswith("FROM fact_availability"):
            cursor.fetchone.return_value = (2, 1, 1, 1, 0)
        elif query.endswith("FROM fact_review_daily"):
            cursor.fetchone.return_value = (2, reviews)
        elif query.endswith("FROM vw_neighborhood_kpis_fast"):
            cursor.fetchone.return_value = (1, 2)
        elif query.endswith("FROM vw_listing_catalog"):
            cursor.fetchone.return_value = (2, 2, 1)
        elif query.endswith("FROM vw_listing_details"):
            cursor.fetchone.return_value = (2, 2, 1, 2, 1)
        elif params:
            assert "%(listing_id)s" in query
            benchmark = {
                10452: (463, 689, Decimal("98.43"), "Below Market Benchmark", Decimal("-30.06"),
                        Decimal("68.84"), Decimal("145.70"), Decimal("61.31"), Decimal("17898.64")),
                2539: (15, 17, Decimal("132.00"), "Insufficient Comparables", None,
                       None, None, None, None),
            }
            cursor.description = [(name,) for name in (
                "listing_id", "ComparableListings", "TotalComparableListings",
                "MedianComparablePrice", "PricePosition", "PriceDifferencePercentage",
                "ListingPrice", "AvgComparablePrice", "AvgComparableOccupancy", "AvgComparableRevenue",
            )]
            listing_id = params["listing_id"]
            cursor.fetchall.return_value = [(listing_id, *benchmark[listing_id])]
        else:
            raise AssertionError(f"Unexpected query: {query}")

    cursor.execute.side_effect = execute
    return connection, checked_views


def test_publication_reads_all_views_and_returns_json_evidence(publication):
    connection, checked_views = _mock_reference_database(publication)

    result = verify_publication(connection, publication.path, "candidate")

    assert result["passed"] is True
    assert result["table_rows"] == publication.counts
    assert result["fast_neighborhood_listing_nights"] == 2
    assert result["reviews_represented"] == 3
    assert result["host_analytics_benchmarks"]["10452"]["MedianComparablePrice"] == "98.43"
    assert set(checked_views) == set(PUBLIC_VIEWS)
    assert len(checked_views) == 12
    assert json.loads(json.dumps(result)) == result
    connection.close.assert_not_called()


def test_publication_rejects_a_review_sum_mismatch(publication):
    connection, _ = _mock_reference_database(publication, reviews=2)
    with pytest.raises(ValueError, match="reviews represented"):
        verify_publication(connection, publication.path, "candidate")
