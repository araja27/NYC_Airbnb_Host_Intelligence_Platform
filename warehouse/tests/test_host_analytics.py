from unittest.mock import Mock

import pandas as pd
import pytest

from airbnb_warehouse import host_analytics


def test_warehouse_views_keep_original_order_and_dataframe_columns():
    cursor = Mock()
    cursor.description = [("PortfolioSize",), ("TotalHosts",)]
    cursor.fetchall.return_value = [("1 Listing", 5)]
    connection = Mock()
    connection.cursor.return_value = cursor

    frame = host_analytics.get_host_portfolio(connection)

    cursor.execute.assert_called_once_with(
        "SELECT * FROM vw_host_portfolio ORDER BY PortfolioOrder", ()
    )
    cursor.close.assert_called_once()
    pd.testing.assert_frame_equal(
        frame, pd.DataFrame([("1 Listing", 5)], columns=["PortfolioSize", "TotalHosts"])
    )


@pytest.mark.parametrize(
    "query_method",
    [
        host_analytics.get_listing_details,
        host_analytics.get_listing_benchmark,
        host_analytics.get_comparable_properties,
    ],
)
def test_listing_queries_bind_exact_bigint_and_keep_cursor_description(query_method):
    exact_id = 1234567890123456789
    cursor = Mock()
    cursor.description = [("listing_id",), ("host_id",)]
    cursor.fetchall.return_value = [(exact_id, exact_id - 1), (exact_id + 1, None)]
    connection = Mock()
    connection.cursor.return_value = cursor

    frame = query_method(connection, str(exact_id))

    query, params = cursor.execute.call_args.args
    assert "vw_listing_details" in query
    assert "%(listing_id)s" in query and ":listing_id" not in query
    assert str(exact_id) not in query
    assert params == {"listing_id": exact_id}
    assert list(frame.columns) == ["listing_id", "host_id"]
    assert list(frame["listing_id"]) == [exact_id, exact_id + 1]
    assert frame["host_id"].iloc[0] == exact_id - 1
    assert pd.isna(frame["host_id"].iloc[1])
    cursor.close.assert_called_once()


def test_remote_connection_defaults_to_warehouse_and_verifies_tls(monkeypatch):
    for key, value in {
        "MYSQL_HOST": "private-db.example.org",
        "MYSQL_USER": "dashboard_reader",
        "MYSQL_SSL_CA": "/path/to/ca.pem",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("MYSQL_DATABASE", raising=False)
    monkeypatch.delenv("AIRBNB_DW_DATABASE", raising=False)
    connect = Mock()
    monkeypatch.setattr(host_analytics.pymysql, "connect", connect)

    assert host_analytics.connect_database("example-password") is connect.return_value
    assert connect.call_args.kwargs["database"] == "airbnb_dw"
    assert connect.call_args.kwargs["ssl_verify_identity"] is True
    assert connect.call_args.kwargs["ssl_verify_cert"] is True
