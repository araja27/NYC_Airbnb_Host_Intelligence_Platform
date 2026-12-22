"""Host Intelligence functions backed by analytical warehouse views."""

from __future__ import annotations

import os
from collections.abc import Mapping
from numbers import Integral
from pathlib import Path

import pandas as pd
import pymysql


_SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def connect_database(password=None):
    """Open a PyMySQL connection to the analytical warehouse.

    Pass a DB-API connection directly to the analytics functions when the app
    already manages one. This helper accepts the original MYSQL_* settings and
    falls back to the warehouse's AIRBNB_RDS_* and AIRBNB_DW_* settings. Set
    MYSQL_SSL_CA or AIRBNB_RDS_CA for a remote database.
    """
    host = os.environ.get("MYSQL_HOST") or os.environ.get("AIRBNB_RDS_HOST") or "localhost"
    ca = os.environ.get("MYSQL_SSL_CA") or os.environ.get("AIRBNB_RDS_CA")
    tls_options = {}
    if ca:
        tls_options = {
            "ssl_ca": ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }
    elif host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Set MYSQL_SSL_CA or AIRBNB_RDS_CA for remote warehouse access.")

    if password is None:
        password = os.environ.get("MYSQL_PASSWORD")
    if password is None:
        password = os.environ["AIRBNB_DW_PASSWORD"]
    return pymysql.connect(
        host=host,
        user=os.environ.get("MYSQL_USER") or os.environ.get("AIRBNB_DW_USER") or "root",
        password=password,
        port=int(os.environ.get("MYSQL_PORT", "3306")),
        database=os.environ.get("MYSQL_DATABASE") or os.environ.get("AIRBNB_DW_DATABASE") or "airbnb_dw",
        charset="utf8mb4",
        **tls_options,
    )


def query_to_dataframe(connection, query, params=()):
    """Run a bound SQL query and return its columns and rows as a DataFrame."""
    cursor = connection.cursor()
    try:
        cursor.execute(query, params)
        columns = [column[0] for column in cursor.description]
        rows = [
            tuple(row[column] for column in columns) if isinstance(row, Mapping) else row
            for row in cursor.fetchall()
        ]
        frame = pd.DataFrame(rows, columns=columns)
        # A nullable BIGINT column must not become floating point in pandas.
        for index, name in enumerate(columns):
            if name in {"listing_id", "host_id"}:
                values = [row[index] for row in rows]
                if any(value is None for value in values):
                    frame[name] = pd.array(values, dtype="Int64")
        return frame
    finally:
        cursor.close()


def get_host_portfolio(connection):
    """Return the source portfolio bands in their original order."""
    return query_to_dataframe(connection, "SELECT * FROM vw_host_portfolio ORDER BY PortfolioOrder")


def get_superhost_performance(connection):
    """Return the original Superhost comparison columns."""
    return query_to_dataframe(connection, "SELECT * FROM vw_superhost_performance ORDER BY HostType DESC")


def get_amenity_price_analysis(connection):
    """Return the original adjusted amenity price differences."""
    return query_to_dataframe(
        connection,
        "SELECT * FROM vw_amenity_price_analysis ORDER BY AdjustedPriceDifference DESC",
    )


def _listing_parameter(listing_id):
    if isinstance(listing_id, bool) or not isinstance(listing_id, (str, Integral)):
        raise ValueError("listing_id must be an exact integer or integer string.")
    parsed = int(listing_id)
    if not 0 < parsed <= 2**63 - 1:
        raise ValueError("listing_id must be a positive signed BIGINT.")
    return {"listing_id": parsed}


def get_listing_details(connection, listing_id):
    """Return the source column names using the warehouse catalog and details.

    The serving views omit availability_365, bathrooms_text, license, and the
    first and last review dates. Those five fields return NULL.
    """
    query = """
        SELECT d.listing_id,
               d.host_id,
               d.listing_name,
               d.neighborhood AS neighbourhood,
               d.borough,
               d.property_type,
               d.room_type,
               d.latitude,
               d.longitude,
               d.accommodates,
               d.bedrooms,
               d.beds,
               d.listed_nightly_price AS price,
               c.minimum_nights,
               c.maximum_nights,
               d.number_of_reviews,
               CAST(d.review_scores_rating AS DECIMAL(4, 2)) AS review_scores_rating,
               NULL AS availability_365,
               CAST(d.source_estimated_occupancy_l365d AS SIGNED) AS estimated_occupancy_l365d,
               d.source_estimated_revenue_l365d AS estimated_revenue_l365d,
               NULL AS bathrooms_text,
               d.description,
               d.amenities_json AS amenities,
               NULL AS license,
               d.review_scores_accuracy,
               d.review_scores_cleanliness,
               d.review_scores_checkin,
               d.review_scores_communication,
               d.review_scores_location,
               d.review_scores_value,
               NULL AS first_review,
               NULL AS last_review,
               d.listing_url,
               d.picture_url,
               d.host_name,
               CASE d.host_is_superhost WHEN 1 THEN 't' WHEN 0 THEN 'f' END AS host_is_superhost
        FROM vw_listing_details d
        JOIN vw_listing_catalog c ON c.listing_id = d.listing_id
        WHERE d.listing_id = %(listing_id)s AND d.host_id IS NOT NULL
    """
    return query_to_dataframe(connection, query, _listing_parameter(listing_id))


def _query_listing_file(connection, filename, listing_id):
    # SQLAlchemy uses :listing_id in the shared files. Both MySQL DB-API
    # drivers use %(listing_id)s for the same bound value.
    query = _SQL_DIR.joinpath(filename).read_text(encoding="utf-8")
    return query_to_dataframe(
        connection, query.replace(":listing_id", "%(listing_id)s"), _listing_parameter(listing_id)
    )


def get_listing_benchmark(connection, listing_id):
    """Return the source capacity-matched, different-host benchmark."""
    return _query_listing_file(connection, "streamlit_listing_benchmark.sql", listing_id)


def get_comparable_properties(connection, listing_id):
    """Return the source nine-column, up-to-ten-row comparable listing sample."""
    return _query_listing_file(connection, "streamlit_host_analytics_comparables.sql", listing_id)
