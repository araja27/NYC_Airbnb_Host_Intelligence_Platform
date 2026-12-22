"""
Airbnb NYC Market Intelligence

Run:
    python -m streamlit run app.py

Requires:
    Python 3.11 or newer
    pandas
    streamlit
    pymysql
    altair

This version integrates the live AWS RDS data warehouse,
individual property benchmarking, and a review-grounded
RAG assistant using ChromaDB and OpenAI.
"""

from pathlib import Path
from urllib.parse import urlsplit
import tomllib
import json
import pandas as pd
import pymysql
import streamlit as st
import altair as alt


# ============================================================
# Part 1: Read the connection settings
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

st.set_page_config(page_title="Airbnb NYC", layout="wide")

# Airbnb-inspired color palette
AIRBNB_CORAL = "#FF5A5F"
AIRBNB_PINK = "#FF385C"
AIRBNB_TEAL = "#00A699"
AIRBNB_ORANGE = "#FC642D"
AIRBNB_CHARCOAL = "#484848"
AIRBNB_GRAY = "#767676"
AIRBNB_WHITE = "#FFFFFF"

# Read credentials from the configuration file.
# Do not put passwords directly in this script.
try:
    with (BASE_DIR / ".streamlit" / "parameters.toml").open("rb") as file:
        settings = tomllib.load(file)

except (OSError, ValueError):
    st.error("Check .streamlit/parameters.toml in your project folder.")
    st.stop()


# ============================================================
# Part 2: Connect to the warehouse and define helper functions
# ============================================================

def connect_warehouse():
    """Open an encrypted connection to the warehouse."""

    config = settings["warehouse"]

    return pymysql.connect(
        host=config["host"],
        port=int(config["port"]),
        database=config["database"],
        user=config["user"],
        password=config["password"],
        charset="utf8mb4",
        ssl_ca=str(BASE_DIR / "certs" / "global-bundle.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        connect_timeout=10,
        read_timeout=600,
        autocommit=True,
    )


@st.cache_data(ttl=300, max_entries=128)
def warehouse_query(query, params=None):
    """Run a SQL query and temporarily cache its results."""

    connection = connect_warehouse()

    try:
        with connection.cursor() as cursor:
            cursor.execute(query, params)

            rows = cursor.fetchall()
            columns = [column[0] for column in cursor.description]

        return pd.DataFrame(rows, columns=columns)

    finally:
        # Always close the connection after the query.
        connection.close()


def read_query(query, params=None):
    """Show an error if a query fails without crashing the page."""

    try:
        return warehouse_query(query, params)

    except (pymysql.MySQLError, OSError, KeyError, ValueError) as error:
        st.error(
            f"Warehouse request failed ({type(error).__name__}). "
            "Check VPN, configuration and view access."
        )
        return None


# These are the rating columns available in the warehouse.
RATINGS = {
    "Overall": "review_scores_rating",
    "Accuracy": "review_scores_accuracy",
    "Cleanliness": "review_scores_cleanliness",
    "Check-in": "review_scores_checkin",
    "Communication": "review_scores_communication",
    "Location": "review_scores_location",
    "Value": "review_scores_value",
}


@st.cache_data(ttl=300)
def load_data():
    """Load the listing catalog and its main property details."""

    # Keep all listings, including listings without a price.
    # Read listing and host IDs as text so large IDs stay exact.
    # Long descriptions and amenities are loaded separately
    # when the user selects a particular listing.

    query = """
        SELECT
            CAST(c.listing_id AS CHAR) AS listing_id,
            c.listing_name,
            CAST(c.host_id AS CHAR) AS host_id,
            c.borough,
            c.neighborhood,
            c.latitude,
            c.longitude,
            c.room_type,
            c.property_type,
            c.accommodates,
            c.bathrooms,
            c.bedrooms,
            c.beds,
            c.listed_nightly_price,
            c.minimum_nights,
            c.maximum_nights,
            c.instant_bookable,
            c.number_of_reviews,
            c.review_scores_rating,
            c.last_scraped,
            d.host_name,
            d.host_is_superhost,
            d.review_scores_accuracy,
            d.review_scores_cleanliness,
            d.review_scores_checkin,
            d.review_scores_communication,
            d.review_scores_location,
            d.review_scores_value,
            d.source_estimated_occupancy_l365d,
            d.source_estimated_revenue_l365d
        FROM vw_listing_catalog c
        LEFT JOIN vw_listing_details d
            ON c.listing_id = d.listing_id
        ORDER BY c.listing_id
    """

    listings = warehouse_query(query)

    listings["listing_id"] = listings["listing_id"].astype("string")
    listings["host_id"] = listings["host_id"].astype("string")

    # Each listing should appear exactly once.
    if (
        listings["listing_id"].isna().any()
        or listings["listing_id"].duplicated().any()
    ):
        raise ValueError("Listing catalog join did not return unique listing IDs.")

    numeric_columns = [
        "listed_nightly_price",
        "host_is_superhost",
        "source_estimated_occupancy_l365d",
        "source_estimated_revenue_l365d",
        *RATINGS.values(),
    ]

    for column in numeric_columns:
        listings[column] = pd.to_numeric(listings[column], errors="raise")

    # Calculate each host's listing count across all of NYC
    # before applying any page filters.
    counts = listings.groupby("host_id")["listing_id"].nunique()
    listings["nyc_listing_count"] = listings["host_id"].map(counts)

    lookup = listings[["listing_id", "listing_name"]].copy()

    return listings, lookup


def money(value):
    """Display a price or show that it is unavailable."""

    if pd.isna(value):
        return "Unavailable"

    return f"${value:,.2f}"


def number(value):
    """Display a whole number with commas."""

    if pd.isna(value):
        return "Unavailable"

    return f"{int(value):,}"


# ------------------------------------------------------------
# Presentation and formatting functions
# ------------------------------------------------------------

# Use readable labels without changing warehouse column names.
COLUMN_LABELS = {
    "listing_id": "Listing ID",
    "listing_key": "Warehouse listing key",
    "listing_name": "Listing name",
    "host_id": "Host ID",
    "host_name": "Host name",
    "host_is_superhost": "Superhost",
    "nyc_listing_count": "NYC listings managed",
    "borough": "Borough",
    "neighborhood": "Neighborhood",
    "property_type": "Property type",
    "room_type": "Room type",
    "accommodates": "Guest capacity",
    "bedrooms": "Bedrooms",
    "beds": "Beds",
    "bathrooms": "Bathrooms",
    "minimum_nights": "Minimum nights",
    "maximum_nights": "Maximum nights",
    "instant_bookable": "Instant booking available",
    "last_scraped": "Last scraped date",
    "latitude": "Latitude",
    "longitude": "Longitude",
    "description": "Description",
    "amenities_json": "Amenities",
    "listing_url": "Airbnb listing link",
    "picture_url": "Property image URL",
    "listed_nightly_price": "Listed nightly price ($)",
    "average_listed_nightly_price": "Average listed nightly price ($)",
    "median_listed_price": "Median nightly price ($)",
    "average_listed_price": "Average nightly price ($)",
    "number_of_reviews": "Number of reviews",
    "review_count": "Review count",
    "reviewed_listings": "Reviewed listings",
    "review_scores_rating": "Overall rating",
    "review_scores_accuracy": "Accuracy rating",
    "review_scores_cleanliness": "Cleanliness rating",
    "review_scores_checkin": "Check-in rating",
    "review_scores_communication": "Communication rating",
    "review_scores_location": "Location rating",
    "review_scores_value": "Value rating",
    "average_rating": "Average rating",
    "average_review_rating": "Average review rating",
    "listing_count": "Total listings",
    "priced_listing_count": "Listings with prices",
    "rated_listing_count": "Listings with ratings",
    "active_listings": "Active listings",
    "listing_nights": "Listing-nights",
    "hosts": "Hosts",
    "listings": "Listings",
    "calendar_year": "Year",
    "calendar_month": "Month number",
    "estimated_occupancy_proxy": "Calendar unavailable fraction (0–1)",
    "estimated_revenue_upper_bound": "Estimated revenue upper bound ($)",
    "source_estimated_occupancy_l365d": "Estimated occupied nights (365 days)",
    "source_estimated_revenue_l365d": "Estimated revenue (365 days, $)",
    "average_estimated_occupied_nights_l365d":
        "Average estimated occupied nights (365 days)",
    "average_estimated_revenue_l365d":
        "Average estimated revenue (365 days, $)",
    "occupancy_estimate_listing_count": "Listings with occupancy estimates",
    "revenue_estimate_listing_count": "Listings with revenue estimates",
    "comparable_median_price": "Comparable median price ($)",
    "comparable_average_price": "Comparable average price ($)",
    "comparable_peer_count": "Priced comparable listings",
    "price_gap": "Price difference ($)",
    "price_position": "Price position",
    "listings_from_multi_listing_hosts": "Listings managed by multi-listing hosts",
    "multi_listing_host_share": "Multi-listing host share (0–1)",

    # Host portfolio analysis
    "PortfolioSize": "Portfolio size",
    "PortfolioOrder": "Portfolio order",
    "TotalHosts": "Total hosts",
    "TotalListings": "Total listings",
    "HostPercentage": "Share of hosts (%)",
    "ListingPercentage": "Share of listings (%)",
    "ListingsWithPrice": "Listings with prices",
    "AvgNightlyPrice": "Average nightly price ($)",
    "ListingsWithRating": "Listings with ratings",
    "AvgReviewRating": "Average review rating",
    "ListingsWithOccupancyEstimate": "Listings with occupancy estimates",
    "AvgEstimatedOccupancy": "Average estimated occupied nights",
    "ListingsWithRevenueEstimate": "Listings with revenue estimates",
    "AvgEstimatedRevenue": "Average estimated revenue ($)",

    # Superhost analysis
    "HostType": "Host type",
    "AvgListingsPerHost": "Average listings per host",
    "AvgReviewCount": "Average review count",
    "AvgAccuracy": "Average accuracy rating",
    "AvgCleanliness": "Average cleanliness rating",
    "AvgCheckin": "Average check-in rating",
    "AvgCommunication": "Average communication rating",
    "AvgLocation": "Average location rating",
    "AvgValue": "Average value rating",

    # Amenity analysis
    "amenity_name": "Amenity",
    "ComparableSegments": "Comparable market groups",
    "ListingsWithAmenity": "Listings with amenity",
    "ListingsWithoutAmenity": "Listings without amenity",
    "AdjustedPriceDifference": "Adjusted price difference ($)",
}


def friendly_label(column):
    """Return a readable field name for display only."""

    return COLUMN_LABELS.get(
        column,
        column.replace("_", " ").capitalize()
        if isinstance(column, str) and "_" in column else column,
    )


def show_table(frame, **kwargs):
    """Rename displayed columns while preserving numeric data and exact IDs."""

    st.dataframe(frame.rename(columns=friendly_label), **kwargs)


def display_value(field, value):
    """Display missing property values and booking status accurately."""

    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return "Unavailable"

    if field in ["host_is_superhost", "instant_bookable"]:
        if value == 1:
            return "Yes"
        if value == 0:
            return "No"
        return "Unavailable"

    return str(value)


def show_fields(selected, fields):
    """Display property details and ratings in a readable two-column table."""

    display = pd.DataFrame({
        "Field": [friendly_label(field) for field in fields],
        "Value": [display_value(field, selected[field]) for field in fields],
    })

    show_table(display, hide_index=True)


def parse_amenities(raw):
    """Convert the JSON array into readable amenity names."""

    try:
        values = json.loads(raw) if isinstance(raw, (str, bytes)) else raw

    except (ValueError, TypeError):
        return None

    if not isinstance(values, list):
        return None

    return [
        item.strip() for item in values
        if isinstance(item, str) and item.strip()
    ]


def valid_web_url(value):
    """Check that a stored URL is an HTTP(S) link."""

    if not isinstance(value, str):
        return False

    try:
        parsed = urlsplit(value)
        return parsed.scheme in ("http", "https") and bool(parsed.hostname)

    except ValueError:
        return False


# ------------------------------------------------------------
# Chart functions
# ------------------------------------------------------------

def bar(frame, category, value, label, domain=None, title=None):
    """Create horizontal bars with readable labels and the input row order."""

    data = frame[[category, value]].copy()
    data[value] = pd.to_numeric(data[value], errors="raise")
    data = data.dropna()

    if data.empty:
        st.info("No values are available for this selection.")
        return

    data.columns = ["Category", "Value"]
    data["Category"] = data["Category"].astype(str)

    category_order = data["Category"].drop_duplicates().tolist()

    if domain is None:
        scale = alt.Scale(zero=True)
    else:
        scale = alt.Scale(domain=domain, nice=False)

    chart = alt.Chart(data).mark_bar(color=AIRBNB_CORAL).encode(
        x=alt.X("Value:Q", title=label, scale=scale),
        y=alt.Y(
            "Category:N",
            title=None,
            sort=category_order,
            axis=alt.Axis(labelLimit=500),
        ),
        tooltip=[
            alt.Tooltip("Category:N", title=friendly_label(category)),
            alt.Tooltip("Value:Q", title=label, format=",.2f"),
        ],
    ).properties(height=max(150, len(category_order) * 30))

    if title is not None:
        chart = chart.properties(title=title)

    st.altair_chart(chart, use_container_width=True)


def availability_chart(frame):
    """Show actual calendar months and use a fixed 0–100% scale."""

    data = frame[["Month", "Available (%)", "Unavailable (%)"]].copy()
    data = data.dropna(subset=["Month"]).sort_values("Month")

    if data.empty:
        st.info("No calendar availability data is available.")
        return

    for field in ["Available (%)", "Unavailable (%)"]:
        data[field] = pd.to_numeric(data[field], errors="raise")

    data["Month label"] = data["Month"].dt.strftime("%b %Y")
    month_order = data["Month label"].drop_duplicates().tolist()

    chart_data = data.melt(
        id_vars=["Month", "Month label"],
        value_vars=["Available (%)", "Unavailable (%)"],
        var_name="Availability",
        value_name="Percentage",
    )

    chart = alt.Chart(chart_data).mark_line(point=True).encode(
        x=alt.X(
            "Month label:N",
            title="Month",
            sort=month_order,
            axis=alt.Axis(labelAngle=-45),
        ),
        y=alt.Y(
            "Percentage:Q",
            title="Calendar dates (%)",
            scale=alt.Scale(domain=[0, 100], nice=False),
            axis=alt.Axis(values=[0, 20, 40, 60, 80, 100]),
        ),
        color=alt.Color(
            "Availability:N",
            title="Calendar status",
            scale=alt.Scale(
                domain=["Available (%)", "Unavailable (%)"],
                range=[AIRBNB_TEAL, AIRBNB_CORAL],
            ),
        ),
        order=alt.Order("Month:T", sort="ascending"),
        tooltip=[
            alt.Tooltip("Month label:N", title="Month"),
            alt.Tooltip("Availability:N", title="Calendar status"),
            alt.Tooltip("Percentage:Q", title="Percentage (%)", format=".2f"),
        ],
    ).properties(height=350, title="Monthly calendar availability")

    st.altair_chart(chart, use_container_width=True)


# ------------------------------------------------------------
# Filtering and calendar functions
# ------------------------------------------------------------

def filter_frame(frame, key, fields):
    """Add filters and return the matching rows."""

    result = frame.copy()

    for column, label in fields:
        options = ["All"] + sorted(result[column].dropna().unique().tolist())

        widget_key = f"{key}_{column}"

        # Reset a filter if its previous value is no longer available.
        if st.session_state.get(widget_key) not in options:
            st.session_state[widget_key] = "All"

        choice = st.selectbox(label, options, key=widget_key)

        if choice != "All":
            result = result[result[column] == choice]

    return result.copy()


def add_month(frame):
    """Combine the year and month columns into a date."""

    frame = frame.copy()

    frame["Month"] = pd.to_datetime({
        "year": frame["calendar_year"],
        "month": frame["calendar_month"],
        "day": 1,
    })

    return frame.sort_values("Month")


def calendar_rates(frame, group):
    """Combine calendar rates using listing-night weights."""

    data = frame.copy()

    data["listing_nights"] = pd.to_numeric(data["listing_nights"])
    data["estimated_occupancy_proxy"] = pd.to_numeric(
        data["estimated_occupancy_proxy"]
    )

    data = data.dropna(
        subset=["listing_nights", "estimated_occupancy_proxy"]
    )

    data = data[data["listing_nights"] > 0].copy()

    # Larger groups receive more weight.
    # The result is approximate because the view's rates are rounded.
    data["unavailable_weight"] = (
        data["listing_nights"] * data["estimated_occupancy_proxy"]
    )

    totals = data.groupby(group, dropna=False)[
        ["listing_nights", "unavailable_weight"]
    ].sum()

    totals["Unavailable (%)"] = (
        100 * totals["unavailable_weight"] / totals["listing_nights"]
    )

    totals["Available (%)"] = 100 - totals["Unavailable (%)"]

    return totals.reset_index()


# ------------------------------------------------------------
# Individual listing comparison
# ------------------------------------------------------------

def show_listing_comparison(selected):
    """Show the individual property benchmark using the warehouse."""

    listing_id = int(selected["listing_id"])

    st.subheader("Compare this listing with similar properties")

    if not st.checkbox(
        "Show listing comparisons",
        key=f"compare_{listing_id}"
    ):
        return

    st.caption(
        "Comparable properties share the same borough, neighborhood, "
        "room type and guest capacity. Properties belonging to the "
        "selected listing's host are excluded."
    )

    # Read the validated SQL queries.
    try:
        benchmark_sql = (
            BASE_DIR / "warehouse" / "sql" / "streamlit_listing_benchmark.sql"
        ).read_text(encoding="utf-8")

        comparable_sql = (
            BASE_DIR / "warehouse" / "sql" / "streamlit_individual_comparables.sql"
        ).read_text(encoding="utf-8")

    except OSError:
        st.error("Check that both benchmark SQL files are in warehouse/sql.")
        return

    # Convert the SQL parameter names into PyMySQL placeholders.
    benchmark_sql = benchmark_sql.replace(":listing_id", "%s")

    comparable_sql = (
        comparable_sql
        .replace(":listing_id", "%s")
        .replace(":result_limit", "%s")
    )

    with st.spinner("Loading the warehouse price benchmark..."):
        benchmark = read_query(benchmark_sql, (listing_id,))

    if benchmark is None:
        return

    if len(benchmark) != 1:
        st.info("No unique benchmark was returned for this listing.")
        return

    row = benchmark.iloc[0]

    def decimal_value(value):
        return "Unavailable" if pd.isna(value) else f"{value:,.2f}"

    # --------------------------------------------------------
    # Price benchmarking
    # --------------------------------------------------------

    st.subheader("Price benchmark")

    a, b, c = st.columns(3)

    a.metric("Listed nightly price", money(row["ListingPrice"]))
    b.metric("Total comparable listings", number(row["TotalComparableListings"]))
    c.metric("Priced comparable listings", number(row["ComparableListings"]))

    a, b, c = st.columns(3)

    a.metric("Average comparable price", money(row["AvgComparablePrice"]))
    b.metric("Median comparable price", money(row["MedianComparablePrice"]))

    difference = row["PriceDifferencePercentage"]

    c.metric(
        "Difference from comparable median",
        "Unavailable" if pd.isna(difference) else f"{difference:+.2f}%"
    )

    st.write("Price classification:", row["PricePosition"])

    st.caption(
        "Price classification uses positive comparable prices, "
        "requires at least 20 priced comparables, and uses a "
        "±15% range around the comparable median."
    )

    # --------------------------------------------------------
    # Guest rating benchmarking
    # --------------------------------------------------------

    st.subheader("Guest rating benchmark")

    a, b, c = st.columns(3)

    a.metric("Listing rating", decimal_value(row["ListingRating"]))
    b.metric("Average comparable rating", decimal_value(row["AvgComparableRating"]))
    c.metric("Rating difference", decimal_value(row["RatingDifference"]))

    st.caption(
        f"Priced comparables with ratings: "
        f"{number(row['ComparablesWithRating'])}"
    )

    # --------------------------------------------------------
    # Estimated occupancy benchmarking
    # --------------------------------------------------------

    st.subheader("Estimated occupancy benchmark")

    a, b, c = st.columns(3)

    a.metric(
        "Listing estimated occupied nights",
        number(row["ListingEstimatedOccupancy"])
    )

    b.metric(
        "Average comparable occupied nights",
        decimal_value(row["AvgComparableOccupancy"])
    )

    c.metric(
        "Estimated occupancy difference (nights)",
        decimal_value(row["EstimatedOccupancyDifference"])
    )

    st.caption(
        f"Comparables with occupancy estimates: "
        f"{number(row['ComparablesWithOccupancyEstimate'])}"
    )

    # --------------------------------------------------------
    # Estimated revenue benchmarking
    # --------------------------------------------------------

    st.subheader("Estimated annual revenue benchmark")

    a, b, c = st.columns(3)

    a.metric(
        "Listing estimated revenue",
        money(row["ListingEstimatedRevenue"])
    )

    b.metric(
        "Average comparable estimated revenue",
        money(row["AvgComparableRevenue"])
    )

    c.metric(
        "Estimated revenue difference",
        money(row["EstimatedRevenueDifference"])
    )

    st.write("Revenue position:", row["EstimatedRevenuePosition"])

    st.caption(
        f"Comparables with revenue estimates: "
        f"{number(row['ComparablesWithRevenueEstimate'])}"
    )

    st.caption(
        "Occupancy and revenue comparisons use the full comparable "
        "cohort, excluding missing estimates for each calculation. "
        "Differences require at least 20 valid comparable estimates. "
        "These are source-provided estimates, not confirmed bookings "
        "or earnings."
    )

    # --------------------------------------------------------
    # Display individual comparable properties
    # --------------------------------------------------------

    st.subheader("Comparable properties")

    result_limit = st.selectbox(
        "Maximum comparable properties to display",
        [10, 20, 50],
        index=1,
        key=f"peer_limit_{listing_id}"
    )

    with st.spinner("Loading comparable properties..."):
        comparables = read_query(
            comparable_sql,
            (listing_id, int(result_limit))
        )

    if comparables is None:
        return

    if comparables.empty:
        st.info("No positively priced comparable properties were found.")
        return

    # Preserve exact listing IDs.
    comparables["listing_id"] = comparables["listing_id"].astype("string")

    show_table(comparables, hide_index=True)

    st.caption(
        f"Showing {len(comparables):,} comparable properties. "
        "The display limit does not change the benchmark calculations."
    )

# ============================================================
# Part 3: Page navigation
# ============================================================

st.title("Airbnb NYC Market Intelligence")

st.caption("Inside Airbnb NYC: September 14, 2026 snapshot.")

page = st.sidebar.radio(
    "Page",
    [
        "Dashboard",
        "Listings & Reviews",
        "Guest Concierge",
        "Warehouse Analytics",
    ],
)

# Clear cached query results so the app reads the warehouse again.
# This does not run the upstream ETL pipeline.
if st.sidebar.button("Refresh loaded data"):
    st.cache_data.clear()


# ============================================================
# Part 4: Guest Concierge
# ============================================================

if page == "Guest Concierge":
    import math

    st.header("Guest Concierge")

    # Load the functions from concierge/rag.py.
    try:
        from concierge import rag as RAG
    except Exception as error:
        st.error(
            f"Could not load concierge/rag.py ({type(error).__name__}). "
            "Check that concierge/rag.py is present "
            "and its required packages are installed."
        )
        st.stop()

    st.write(
        "Ask about NYC Airbnb listings, neighborhoods "
        "and guest experiences."
    )

    st.caption(
        "Answers use historical reviews and listing descriptions "
        "from the September 2026 snapshot. "
        "Each question is answered separately; include the listing "
        "or neighborhood in each question or use the filters."
    )

    # These filters apply to the next question you submit.
    with st.expander("Search filters"):

        borough_filter = st.selectbox(
            "Borough",
            ["All"] + list(RAG.BOROUGHS),
            key="concierge_borough",
        )

        room_filter = st.selectbox(
            "Room type",
            ["All"] + list(RAG.ROOM_TYPES),
            key="concierge_room",
        )

        neighborhood_filter = st.text_input(
            "Neighborhood (optional)",
            key="concierge_neighborhood",
            help="Use the exact neighborhood spelling in the review data.",
        ).strip()

        listing_filter = st.text_input(
            "Listing ID (optional)",
            key="concierge_listing",
        ).strip()

        price_filter = st.number_input(
            "Snapshot nightly price under ($; 0 means no limit)",
            min_value=0.0,
            value=0.0,
            step=10.0,
            key="concierge_price",
        )

        compare_superhosts_filter = st.checkbox(
            "Compare Superhosts and non-Superhosts",
            value=False,
            key="concierge_superhosts",
            help=(
                "Compare guest experiences using reviews from "
                "Superhosts and non-Superhosts."
            ),
        )

    filters = {
        "borough": (
            None if borough_filter == "All" else borough_filter
        ),
        "neighbourhood": neighborhood_filter or None,
        "room_type": (
            None if room_filter == "All" else room_filter
        ),
        "listing_id": listing_filter or None,
        "max_price": price_filter if price_filter > 0 else None,
        "compare_superhosts": compare_superhosts_filter,
    }

    # Record which filters were used for each question.
    selected_filters = []

    for label, value in [
        ("Borough", filters["borough"]),
        ("Neighborhood", filters["neighbourhood"]),
        ("Room type", filters["room_type"]),
        ("Listing ID", filters["listing_id"]),
    ]:
        if value is not None:
            selected_filters.append(f"{label}: {value}")

    if filters["max_price"] is not None:
        selected_filters.append(
            f"Snapshot price under ${price_filter:,.2f}"
        )

    if compare_superhosts_filter:
        selected_filters.append(
            "Comparing Superhosts and non-Superhosts"
        )
        
    filter_note = " | ".join(selected_filters) or "No search filters"

    # Keep messages during the current Streamlit session.
    if "concierge_messages" not in st.session_state:
        st.session_state["concierge_messages"] = []

    if st.button("Clear conversation", key="concierge_clear"):
        st.session_state["concierge_messages"] = []

    # Display a question, an answer with evidence, or an error.
    def show_concierge_message(message):

        with st.chat_message(message["role"]):

            if message["role"] == "user":
                st.write(message["content"])
                st.caption(
                    message.get("filter_note", "Filters were not saved.")
                )

            elif "error" in message:
                st.error(message["error"])

            else:
                try:
                    result = message["result"]
                    st.write(result["answer"])

                    evidence = result["evidence"]

                    if evidence:
                        with st.expander(
                            "View supporting evidence "
                            f"({len(evidence)} documents)"
                        ):
                            for hit in evidence:
                                st.text(RAG.format_label(hit))
                                st.text(hit["document"])
                                st.divider()
                    else:
                        st.caption(
                            "No supporting documents were returned."
                        )

                except (KeyError, TypeError, ValueError, AttributeError):
                    st.error(
                        "This saved response could not be displayed. "
                        "Clear the conversation and try again."
                    )

    # Display previous messages without requesting new AI answers.
    for message in st.session_state["concierge_messages"]:
        show_concierge_message(message)

    # Read the OpenAI key from the settings already loaded by the app.
    openai_config = settings.get("openai", {})

    api_key = (
        openai_config.get("api_key", "")
        if isinstance(openai_config, dict)
        else ""
    )

    api_key = api_key.strip() if isinstance(api_key, str) else ""

    if not api_key:
        st.warning(
            "Add api_key under [openai] "
            "in .streamlit/parameters.toml."
        )

    question = st.chat_input(
        "Ask about an Airbnb listing or neighborhood",
        key="concierge_question",
        disabled=not api_key,
        max_chars=2000,
    )

    if question and question.strip():

        # Validate the filters before saving or sending the question.
        if listing_filter and not (
            listing_filter.isascii() and listing_filter.isdigit()
        ):
            st.error(
                "Listing ID must contain only digits, "
                "without commas or a decimal point."
            )
            st.stop()

        if not math.isfinite(price_filter) or price_filter < 0:
            st.error("Enter a valid price of 0 or more.")
            st.stop()

        question = question.strip()

        user_message = {
            "role": "user",
            "content": question,
            "filters": filters.copy(),
            "filter_note": filter_note,
        }

        st.session_state["concierge_messages"].append(user_message)
        show_concierge_message(user_message)

        try:
            with st.spinner(
                "Searching reviews and generating an answer..."
            ):
                result = RAG.answer_question(
                    question,
                    api_key=api_key,
                    **filters,
                )

            # Check that RAG returned an answer and an evidence list.
            if not isinstance(result, dict):
                raise ValueError("RAG must return a dictionary.")

            if (
                not isinstance(result.get("answer"), str)
                or not result["answer"].strip()
            ):
                raise ValueError("RAG returned no answer text.")

            if not isinstance(result.get("evidence"), list):
                raise ValueError("RAG must return an evidence list.")

            for hit in result["evidence"]:
                if (
                    not isinstance(hit, dict)
                    or not isinstance(hit.get("document"), str)
                ):
                    raise ValueError(
                        "RAG returned an invalid evidence document."
                    )

                RAG.format_label(hit)

            assistant_message = {
                "role": "assistant",
                "result": result,
            }

        except Exception as error:
            # Keep the error visible without exposing private details.
            assistant_message = {
                "role": "assistant",
                "error": (
                    f"Request failed ({type(error).__name__}). "
                    "Check network access, the RAG connection "
                    "and OpenAI settings, then submit the question again."
                ),
            }

        st.session_state["concierge_messages"].append(
            assistant_message
        )
        show_concierge_message(assistant_message)

    # End this page before the other page sections run.
    st.stop()


# ============================================================
# Part 5: Warehouse Analytics
# ============================================================

if page == "Warehouse Analytics":
    st.header("Warehouse Analytics")

    st.caption(
        "Live data from the AWS RDS warehouse. "
        "Filters apply within each section."
    )

    # Load only the selected analysis.
    section = st.radio(
        "Analysis",
        [
            "Borough comparisons",
            "Monthly availability",
            "Price benchmarks",
            "Host portfolios",
            "Source estimates",
            "Detailed ratings",
        ],
        horizontal=True,
    )

    # --------------------------------------------------------
    # Borough comparisons
    # --------------------------------------------------------

    if section == "Borough comparisons":
        market = read_query(
            "SELECT * FROM vw_listing_market_by_borough_room"
        )

        if market is not None:
            market = filter_frame(
                market,
                "market",
                [("borough", "Borough"), ("room_type", "Room type")],
            )

            market["Group"] = (
                market["borough"].fillna("Unknown")
                + " / "
                + market["room_type"].fillna("Unknown")
            )

            st.subheader("Listing supply")
            bar(market, "Group", "listing_count", "Listings")

            st.subheader("Average listed nightly price")
            bar(market, "Group", "average_listed_nightly_price", "USD per night")

            show_table(market.drop(columns="Group"), hide_index=True)

        with st.expander("Neighborhood calendar metrics"):

            if st.checkbox("Load neighborhood metrics"):
                kpis = read_query("SELECT * FROM vw_neighborhood_kpis_fast")

                if kpis is not None:
                    total_nights = pd.to_numeric(kpis["listing_nights"]).sum()

                    st.caption(
                        f"Full snapshot listing-night records: {total_nights:,.0f}"
                    )

                    st.subheader(
                        "Calendar unavailability by borough — all room types"
                    )

                    rates = calendar_rates(kpis, "borough")

                    bar(rates, "borough", "Unavailable (%)", "Unavailable (%)")

                    st.caption(
                        "Approximate weighted rates from rounded "
                        "neighborhood/month rates; the market "
                        "room-type filter does not apply."
                    )

                    kpis = filter_frame(
                        kpis,
                        "neighborhood_kpi",
                        [
                            ("borough", "Borough"),
                            ("neighborhood", "Neighborhood"),
                        ],
                    )

                    kpis = add_month(kpis)

                    kpis["Calendar unavailable (%)"] = (
                        pd.to_numeric(kpis["estimated_occupancy_proxy"]) * 100
                    )

                    show_table(kpis, hide_index=True)

                    st.caption(
                        "Calendar unavailability may reflect "
                        "blocked or booked dates. Revenue upper "
                        "bounds are not actual revenue."
                    )

    # --------------------------------------------------------
    # Monthly calendar availability and review activity
    # --------------------------------------------------------

    elif section == "Monthly availability":
        monthly = read_query("SELECT * FROM vw_monthly_price_occupancy")

        if monthly is not None and not monthly.empty:
            monthly = add_month(monthly)

            rooms = sorted(monthly["room_type"].dropna().unique().tolist())

            if rooms:
                room = st.selectbox("Room type", rooms, key="monthly_room")

                monthly = monthly[monthly["room_type"] == room].copy()

                monthly["Unavailable (%)"] = (
                    pd.to_numeric(monthly["estimated_occupancy_proxy"]) * 100
                )

                monthly["Available (%)"] = 100 - monthly["Unavailable (%)"]

                availability_chart(monthly)

                show_table(monthly, hide_index=True)

            st.caption(
                "Future calendar availability at the snapshot "
                "date, not actual bookings. First and last months "
                "may be partial. Prices use snapshot listing "
                "prices; revenue upper bounds are not earnings."
            )

        if st.checkbox(
            "Show monthly availability for all NYC room types combined"
        ):
            kpis = read_query("SELECT * FROM vw_neighborhood_kpis_fast")

            if kpis is not None:
                combined = calendar_rates(
                    add_month(kpis), "Month"
                ).sort_values("Month")

                availability_chart(combined)

                st.caption(
                    "Approximate citywide rates weighted by "
                    "listing-nights using rounded neighborhood/month rates."
                )

        if st.checkbox("Show monthly review activity"):
            activity = read_query("SELECT * FROM vw_monthly_review_activity")

            if activity is not None:
                activity = filter_frame(
                    activity,
                    "reviews",
                    [
                        ("borough", "Borough"),
                        ("neighborhood", "Neighborhood"),
                    ],
                )

                activity = add_month(activity)

                activity["review_count"] = pd.to_numeric(activity["review_count"])

                st.line_chart(
                    activity.groupby("Month")["review_count"]
                    .sum(min_count=1)
                    .rename("Review count")
                )

                show_table(activity, hide_index=True)

                st.caption(
                    "September 2026 is a partial month because the "
                    "snapshot was collected on September 14, 2026. "
                    "A lower count in that month is not a full-month decline."
                )

    # --------------------------------------------------------
    # Market price benchmarks
    # --------------------------------------------------------

    elif section == "Price benchmarks":
        prices = read_query(
            """
            SELECT
                borough,
                neighborhood,
                room_type,
                listed_nightly_price
            FROM vw_listing_catalog
            """
        )

        if prices is not None:
            prices["listed_nightly_price"] = pd.to_numeric(
                prices["listed_nightly_price"]
            )

            # These are market-group statistics.
            # Individual listing comparisons use the warehouse's
            # separate benchmark, which excludes the selected listing.
            groups = (
                prices.groupby(
                    ["borough", "neighborhood", "room_type"],
                    dropna=False,
                )["listed_nightly_price"]
                .agg(
                    listing_count="size",
                    priced_listing_count="count",
                    median_listed_price="median",
                    average_listed_price="mean",
                )
                .reset_index()
            )

            groups = groups[groups["priced_listing_count"] >= 31].copy()

            groups = filter_frame(
                groups,
                "price",
                [
                    ("borough", "Borough"),
                    ("neighborhood", "Neighborhood"),
                    ("room_type", "Room type"),
                ],
            )

            metric = st.selectbox(
                "Price statistic",
                ["median_listed_price", "average_listed_price"],
                format_func=friendly_label,
            )

            groups["Group"] = (
                groups["borough"].fillna("Unknown")
                + " / "
                + groups["neighborhood"].fillna("Unknown")
                + " / "
                + groups["room_type"].fillna("Unknown")
            )

            groups = groups.sort_values(metric, ascending=False)

            bar(groups.head(15), "Group", metric, "USD per night")

            show_table(groups.drop(columns="Group"), hide_index=True)

            st.caption(
                "Groups require at least 31 priced listings. "
                "This market-group statistic is distinct from "
                "the individual listing benchmark, which excludes "
                "the selected listing according to the warehouse's peer rules."
            )

    # --------------------------------------------------------
    # Host concentration by borough
    # --------------------------------------------------------

    elif section == "Host portfolios":
        hosts = read_query("SELECT * FROM vw_host_concentration")

        if hosts is not None:
            hosts = filter_frame(
                hosts, "host_concentration", [("borough", "Borough")]
            )

            hosts["Multi-listing host share (%)"] = (
                pd.to_numeric(hosts["multi_listing_host_share"]) * 100
            )

            bar(
                hosts, "borough", "Multi-listing host share (%)",
                "Share of listings (%)",
            )

            show_table(hosts, hide_index=True)

            st.caption(
                "Multi-listing hosts manage more than one NYC "
                "listing. Hosts may appear in multiple boroughs, "
                "so do not sum borough host counts."
            )

    # --------------------------------------------------------
    # Source-provided occupancy and revenue estimates
    # --------------------------------------------------------

    elif section == "Source estimates":
        estimates = read_query(
            "SELECT * FROM vw_listing_market_by_borough_room"
        )

        if estimates is not None:
            estimates = filter_frame(
                estimates,
                "estimate",
                [("borough", "Borough"), ("room_type", "Room type")],
            )

            estimates["Group"] = (
                estimates["borough"].fillna("Unknown")
                + " / "
                + estimates["room_type"].fillna("Unknown")
            )

            metrics = {
                "average_estimated_occupied_nights_l365d":
                    "Estimated occupied nights per listing",
                "average_estimated_revenue_l365d":
                    "Estimated revenue per listing (USD)",
            }

            metric = st.selectbox(
                "Source estimate", list(metrics), format_func=metrics.get
            )

            bar(estimates, "Group", metric, metrics[metric])

            if metric == "average_estimated_occupied_nights_l365d":
                count_field = "occupancy_estimate_listing_count"
            else:
                count_field = "revenue_estimate_listing_count"

            show_table(
                estimates[
                    ["borough", "room_type", "listing_count", count_field, metric]
                ],
                hide_index=True,
            )

            st.caption(
                "Inside Airbnb estimates for the prior 365 days; "
                "not confirmed bookings or earnings. Occupancy "
                "is measured in estimated occupied nights, not a percentage."
            )

    # --------------------------------------------------------
    # Detailed guest ratings
    # --------------------------------------------------------

    elif section == "Detailed ratings":
        rating = st.selectbox("Rating", list(RATINGS))

        # The SQL column comes only from the fixed dictionary above.
        field = RATINGS[rating]

        ratings = read_query(
            f"""
            SELECT
                borough,
                room_type,
                COUNT(*) AS listing_count,
                COUNT({field}) AS rated_listing_count,
                AVG({field}) AS average_rating
            FROM vw_listing_details
            GROUP BY borough, room_type
            """
        )

        if ratings is not None:
            ratings = filter_frame(
                ratings,
                "rating",
                [("borough", "Borough"), ("room_type", "Room type")],
            )

            ratings["Group"] = (
                ratings["borough"].fillna("Unknown")
                + " / "
                + ratings["room_type"].fillna("Unknown")
            )

            bar(
                ratings,
                "Group",
                "average_rating",
                f"Average {rating.lower()} rating",
                domain=[0, 5],
                title=f"Average {rating.lower()} rating (out of 5)",
            )

            show_table(ratings.drop(columns="Group"), hide_index=True)

            st.caption(
                "Averages exclude missing ratings and are not weighted by review counts."
            )

    # --------------------------------------------------------
    # Additional Host Intelligence reports
    # --------------------------------------------------------

    st.divider()

    st.subheader("Additional Host Intelligence analyses")

    reports = {
        "Host portfolio groups": (
            "vw_host_portfolio",
            "PortfolioSize",
            "AvgNightlyPrice",
        ),
        "Superhost comparison": (
            "vw_superhost_performance",
            "HostType",
            "AvgNightlyPrice",
        ),
        "Amenity pricing": (
            "vw_amenity_price_analysis",
            "amenity_name",
            "AdjustedPriceDifference",
        ),
    }

    report = st.selectbox("Host analysis", list(reports))

    if st.checkbox("Load host analysis"):
        view, category, value = reports[report]

        # View names come only from the fixed dictionary above.
        result = read_query(f"SELECT * FROM {view}")

        if result is not None:

            if report == "Host portfolio groups":

                # Display the portfolio groups in numerical order.
                result = result.sort_values("PortfolioOrder")

                bar(
                    result,
                    category,
                    "ListingPercentage",
                    "Share of listings (%)",
                    domain=[0, 100],
                    title="Share of listings (%)",
                )

            elif report == "Superhost comparison":
                bar(
                    result,
                    category,
                    "AvgReviewRating",
                    "Average review rating",
                    domain=[0, 5],
                    title="Average review rating (out of 5)",
                )

            else:
                result = result.sort_values(
                    "AdjustedPriceDifference", ascending=False
                )

                st.caption(
                    "Adjusted price differences are associations, not causal effects."
                )

            if report == "Amenity pricing":
                chart_label = "Adjusted price difference (USD)"
            else:
                chart_label = "Average nightly price (USD)"

            bar(result, category, value, chart_label, title=chart_label)

            show_table(result, hide_index=True)

            st.caption(
                "These citywide summaries are independent of "
                "the filters above. Occupancy and revenue fields are source estimates."
            )

    # Stop here so the listing-browser code does not run.
    st.stop()


# ============================================================
# Part 6: Load listings and apply sidebar filters
# ============================================================

with st.spinner("Loading listings from the data warehouse..."):
    try:
        listings, lookup = load_data()

    except (pymysql.MySQLError, OSError, KeyError, ValueError) as error:
        st.error(
            f"Could not load the listing catalog ({type(error).__name__}). "
            "Check VPN, configuration, schema and unique IDs."
        )
        st.stop()

filtered = listings

borough = st.sidebar.selectbox(
    "Borough",
    ["All"] + sorted(listings["borough"].dropna().unique()),
)

if borough != "All":
    filtered = filtered[filtered["borough"] == borough]

neighborhoods = ["All"] + sorted(filtered["neighborhood"].dropna().unique())

if st.session_state.get("neighborhood") not in neighborhoods:
    st.session_state["neighborhood"] = "All"

neighborhood = st.sidebar.selectbox(
    "Neighborhood", neighborhoods, key="neighborhood"
)

if neighborhood != "All":
    filtered = filtered[filtered["neighborhood"] == neighborhood]

room_type = st.sidebar.selectbox(
    "Room type",
    ["All"] + sorted(listings["room_type"].dropna().unique()),
)

if room_type != "All":
    filtered = filtered[filtered["room_type"] == room_type]

if st.sidebar.checkbox("Superhosts only"):
    filtered = filtered[filtered["host_is_superhost"] == 1]

if filtered.empty:
    st.info("No listings match these filters.")
    st.stop()


# ============================================================
# Part 7: Main dashboard
# ============================================================

if page == "Dashboard":
    st.header("NYC Listings Dashboard")

    # Exclude missing prices from price calculations only.
    priced = filtered.dropna(subset=["listed_nightly_price"])

    a, b, c, d = st.columns(4)

    a.metric("Listings", f"{len(filtered):,}")

    b.metric("Hosts", f"{filtered['host_id'].nunique():,}")

    c.metric(
        "Mean listed nightly price",
        money(priced["listed_nightly_price"].mean()),
    )

    d.metric(
        "Median listed nightly price",
        money(priced["listed_nightly_price"].median()),
    )

    st.caption(
        f"Price calculations use {len(priced):,} listings. "
        f"{len(filtered) - len(priced):,} listings have missing "
        "prices and are excluded from price calculations."
    )

    st.subheader("Listing count by borough")

    st.bar_chart(
        filtered.groupby("borough")["listing_id"]
        .nunique()
        .rename("Listings")
        .rename_axis("Borough")
    )

    st.subheader("Mean listed nightly price by borough")

    if priced.empty:
        st.info("No prices are available for this selection.")

    else:
        st.bar_chart(
            priced.groupby("borough")["listed_nightly_price"]
            .mean()
            .rename("Average nightly price ($)")
            .rename_axis("Borough")
        )

    st.subheader("Hosts in the current selection")

    st.caption(
        "NYC listing counts include each host's listings across the full NYC dataset."
    )

    host_table = (
        filtered[["host_id", "host_name", "nyc_listing_count"]]
        .drop_duplicates(subset="host_id")
        .sort_values("nyc_listing_count", ascending=False)
    )

    show_table(host_table, hide_index=True)

    st.stop()


# ============================================================
# Part 8: Listings & Reviews
# ============================================================

st.header("Listings & Reviews")

search_rows = lookup[lookup["listing_id"].isin(filtered["listing_id"])]

search = st.text_input(
    "Search by listing name or exact listing ID"
).strip()

if search:
    if search.isdigit():
        # Search by exact listing ID.
        search_rows = search_rows[
            search_rows["listing_id"] == search
        ]
    else:
        # Search by listing name.
        search_rows = search_rows[
            search_rows["listing_name"].str.contains(
                search,
                case=False,
                regex=False,
                na=False,
            )
        ]

st.caption(f"Matching listings: {len(search_rows):,}")

if search_rows.empty:
    st.info("No matching listings. Change the search or sidebar filters.")
    st.stop()

listing_ids = search_rows["listing_id"].tolist()

names = search_rows.set_index("listing_id")["listing_name"].to_dict()

if st.session_state.get("listing") not in listing_ids:
    st.session_state["listing"] = listing_ids[0]


def listing_label(listing_id):
    """Display a listing's name and exact ID."""

    name = names[listing_id]

    if pd.isna(name):
        name = "Unnamed listing"

    return f"{name} ({listing_id})"


selected_id = st.selectbox(
    "Listing",
    listing_ids,
    key="listing",
    format_func=listing_label,
)

selected = listings[listings["listing_id"] == selected_id].iloc[0]

st.subheader(listing_label(selected_id))

st.metric("Listed nightly price", money(selected["listed_nightly_price"]))

details = [
    "listing_id",
    "host_id",
    "host_name",
    "host_is_superhost",
    "borough",
    "neighborhood",
    "property_type",
    "room_type",
    "accommodates",
    "bedrooms",
    "beds",
    "minimum_nights",
    "maximum_nights",
    "number_of_reviews",
    "review_scores_rating",
    "nyc_listing_count",
]

show_fields(selected, details)

# Load long text and amenities only for the selected listing.
extra = read_query(
    """
    SELECT
        c.amenities_json,
        d.description,
        d.listing_url,
        d.picture_url
    FROM vw_listing_catalog c
    LEFT JOIN vw_listing_details d
        ON c.listing_id = d.listing_id
    WHERE c.listing_id = %s
    """,
    (int(selected_id),),
)

if extra is not None and len(extra) == 1:
    extra = extra.iloc[0]

    st.subheader("Description")
    description = extra["description"]

    if isinstance(description, str) and description.strip():
        description_text = (
            description.replace("<br />", "\n").replace("<br>", "\n")
        )
    else:
        description_text = "Description unavailable."

    st.text(description_text)

    # Clickable Airbnb listing link.
    listing_url = extra["listing_url"]

    if valid_web_url(listing_url):
        st.link_button("View Airbnb listing", listing_url)
    else:
        st.caption("Airbnb listing link unavailable.")

    # Only display the property image when requested.
    picture_url = extra["picture_url"]

    if valid_web_url(picture_url):
        if st.checkbox("Show property image", key=f"picture_{selected_id}"):
            st.image(picture_url, caption="Property image", width=500)
            st.link_button("Open property image", picture_url)
            st.caption("Images from the historical snapshot may no longer load.")
    else:
        st.caption("Property image unavailable.")

    # Display amenities as a readable list.
    with st.expander("Amenities"):
        amenities = parse_amenities(extra["amenities_json"])

        if amenities is None:
            st.info("Amenities unavailable.")

        elif not amenities:
            st.info("No amenities are recorded for this listing.")

        else:
            st.caption(f"{len(amenities):,} recorded amenities")
            st.text("\n".join(f"• {amenity}" for amenity in amenities))

else:
    st.info("Additional listing details are unavailable.")


with st.expander("Additional listing information"):
    show_fields(
        selected,
        ["latitude", "longitude"],
    )


with st.expander("Detailed guest ratings"):
    show_fields(selected, list(RATINGS.values()))


with st.expander("Source-provided estimates"):
    st.caption(
        "Estimated occupied nights and revenue over the "
        "prior 365 days. These are not confirmed bookings or earnings."
    )

    occupied_nights = selected["source_estimated_occupancy_l365d"]

    st.write(
        "Estimated occupied nights:",
        occupied_nights if pd.notna(occupied_nights) else "Unavailable",
    )

    st.write(
        "Estimated revenue:",
        money(selected["source_estimated_revenue_l365d"]),
    )


st.caption(
    f"For questions about guest reviews, visit Guest Concierge "
    f"and use listing ID {selected_id} in the search filters."
)


# Show the warehouse benchmark and the v11 comparable-property table..
show_listing_comparison(selected)