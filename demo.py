"""Two offline examples with fictional records. Run with Python 3.11+."""
import math
from pathlib import Path
import sqlite3

from concierge.rag import build_prompt, build_conditions, to_where


def benchmark():
    # SQLite runs the project's benchmark SQL against a temporary stand-in view.
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_function("floor", 1, math.floor)
    db.execute("""
        CREATE TABLE vw_listing_details (
            listing_id INTEGER, listing_name TEXT, host_id INTEGER,
            borough TEXT, neighborhood TEXT, room_type TEXT, accommodates INTEGER,
            listed_nightly_price REAL, review_scores_rating REAL,
            source_estimated_occupancy_l365d INTEGER, source_estimated_revenue_l365d REAL
        )
    """)
    peers = [(i, i, 90 + i) for i in range(1, 22)]
    # Listing 100 is the subject. 101 belongs to the same host. 102 has no price.
    rows = [(100, 100, 75), (101, 100, 500), (102, 102, None)] + peers
    db.executemany("""
        INSERT INTO vw_listing_details VALUES
        (?, 'Sample studio', ?, 'Brooklyn', 'Bushwick', 'Entire home/apt', 2, ?, 4.8, NULL, NULL)
    """, rows)
    sql = Path(__file__).parent / "warehouse/sql/streamlit_listing_benchmark.sql"
    result = db.execute(sql.read_text(), {"listing_id": 100}).fetchone()
    db.close()
    assert result["ComparableListings"] == 21 and result["MedianComparablePrice"] == 101
    print("1. Host Intelligence")
    for field in ("ListingPrice", "ComparableListings", "MedianComparablePrice",
                  "PriceDifferencePercentage", "PricePosition"):
        print(field, result[field])


def concierge():
    filters = dict(borough="Brooklyn", neighbourhood=None, max_price=150, room_type=None)
    print("\n2. Guest Concierge • simulated retrieval, no API request")
    print("ChromaDB filter", to_where(build_conditions(**filters)))
    evidence = [dict(kind="GUEST REVIEW", id="501", group=None,
                     document="We heard traffic after midnight, even with the windows closed.",
                     metadata=dict(listing_id="100", listing_name="Sample studio", date="2026-05-01"))]
    print(build_prompt("What did guests say about noise at night?", evidence, **filters))


if __name__ == "__main__":
    benchmark()
    concierge()
