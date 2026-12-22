# Import the tools needed to read settings and connect to the databases.
from pathlib import Path
import tomllib

import chromadb
import pymysql


# Find the folder where this Python script is saved.
BASE_DIR = Path(__file__).resolve().parent

# Read the database addresses and login details from the settings file.
with (BASE_DIR / ".streamlit" / "parameters.toml").open("rb") as file:
    settings = tomllib.load(file)


# Part 1: Test the connection to the warehouse


print("Warehouse:")

try:
    # Get the settings listed under [warehouse] in the TOML file.
    config = settings["warehouse"]

    # Connect to the MySQL database using those settings.
    connection = pymysql.connect(
        host=config["host"],
        port=int(config["port"]),
        database=config["database"],
        user=config["user"],
        password=config["password"],
        charset="utf8mb4",  # Support characters such as accents and emojis.

        # Use the AWS certificate to verify the database server.
        ssl_ca=str(BASE_DIR / "certs" / "global-bundle.pem"),
        ssl_verify_cert=True,
        ssl_verify_identity=True,

        connect_timeout=10,  # Wait up to 10 seconds to establish a connection.
        read_timeout=600,    # Wait up to 600 seconds for a database response.
        autocommit=True,     # Finish each database transaction automatically.
    )


    try:
        # A cursor lets Python send SQL queries and read their results.
        with connection.cursor() as cursor:

            # Confirm which database and MySQL account we connected to.
            cursor.execute("SELECT DATABASE(), CURRENT_USER()")
            print("Database and account:", cursor.fetchone())

            # Ask MySQL which encryption method this connection is using.
            cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
            cipher = cursor.fetchone()

            # Stop the warehouse test if no encryption method is reported.
            if not cipher or not cipher[1]:
                raise RuntimeError(
                    "The connection did not report a TLS cipher."
                )

            print("TLS encryption:", cipher[1])

            # Each check contains:
            # 1. A label describing the result.
            # 2. A SQL query that calculates the total.
            # 3. The expected total from the current snapshot.
            checks = [
                (
                    "Listing-nights",
                    "SELECT SUM(listing_nights) FROM vw_neighborhood_kpis_fast",
                    10920077,
                ),
                (
                    "Reviews",
                    "SELECT SUM(review_count) FROM vw_monthly_review_activity",
                    999099,
                ),
                (
                    "Listings",
                    "SELECT COUNT(*) FROM vw_listing_catalog",
                    29918,
                ),
                (
                    "Superhosts",
                    "SELECT COUNT(DISTINCT host_id) FROM vw_listing_details WHERE host_is_superhost = 1",
                    3107,
                ),
                (
                    "Non-Superhosts",
                    "SELECT COUNT(DISTINCT host_id) FROM vw_listing_details WHERE host_is_superhost = 0",
                    13041,
                ),
            ]

            # Run each SQL query and compare its result with the expected total.
            for label, query, expected in checks:
                cursor.execute(query)

                # Read the first value from the single result row.
                value = cursor.fetchone()[0]

                # Convert the count to a whole number.
                # Keep it as None if the query returned no total.
                actual = int(value) if value is not None else None

                # PASS means the totals match.
                # CHECK means the difference needs investigation.
                status = "PASS" if actual == expected else "CHECK"

                print(
                    f"{label}: {actual} | "
                    f"Expected: {expected} | {status}"
                )

    finally:
        # Close the database connection, even if a query fails.
        connection.close()

except Exception as error:
    # Show the warehouse error and allow the ChromaDB test to continue.
    print(
        "Warehouse test failed:",
        type(error).__name__,
        str(error),
    )


# Part 2: Test the connection to the ChromaDB


print("ChromaDB:")

try:
    # Get the settings listed under [chroma] in the TOML file.
    config = settings["chroma"]

    # Connect to the existing ChromaDB server over the network.
    client = chromadb.HttpClient(
        host=config["host"],
        port=int(config["port"]),
    )

    # Display the ChromaDB version running on the server.
    print("ChromaDB server version:", client.get_version())

    # Check both collections against the counts in the reference snapshot.
    for name, expected in [
        ("airbnb_listing", 29917),
        ("airbnb_review", 998658),
    ]:
        # Access an existing collection.
        # No embedding model is needed for this count-only test.
        collection = client.get_collection(
            name=name,
            embedding_function=None,
        )

        # Ask the server how many records are in this collection.
        actual = collection.count()

        # Compare the actual count with the expected count.
        status = "PASS" if actual == expected else "CHECK"

        print(
            f"{name}: {actual} | "
            f"Expected: {expected} | {status}"
        )

except Exception as error:
    # Display the error if the connection or collection check fails.
    print(
        "ChromaDB test failed:",
        type(error).__name__,
        str(error),
    )