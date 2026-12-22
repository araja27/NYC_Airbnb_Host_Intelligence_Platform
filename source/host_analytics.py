import os
from getpass import getpass
import pandas as pd
import mysql.connector

# 1. Database Connection

def connect_database(password=None):

    return mysql.connector.connect(
        host=os.environ.get('MYSQL_HOST', 'localhost'),
        user=os.environ['AIRBNB_OLTP_USER'],
        password=password if password is not None
        else os.environ['MYSQL_PASSWORD'],
        port=int(os.environ.get('MYSQL_PORT', '3306')),
        database=os.environ.get('MYSQL_DATABASE', 'airbnb_nyc'),
        charset='utf8mb4'
    )

def query_to_dataframe(connection, query, params=()):

    cursor = connection.cursor()

    try:
        cursor.execute(query, params)

        rows = cursor.fetchall()
        columns = [column[0] for column in cursor.description]

        return pd.DataFrame(rows, columns=columns)

    finally:
        cursor.close()

# 2. Host Portfolio Analytics

def get_host_portfolio(connection):

    query = '''
        SELECT *
        FROM vw_host_portfolio
        ORDER BY PortfolioOrder
    '''

    return query_to_dataframe(connection, query)

# 3. Superhost Analytics

def get_superhost_performance(connection):

    query = '''
        SELECT *
        FROM vw_superhost_performance
        ORDER BY HostType DESC
    '''

    return query_to_dataframe(connection, query)

# 4. Amenity Pricing Analytics

def get_amenity_price_analysis(connection):

    query = '''
        SELECT *
        FROM vw_amenity_price_analysis
        ORDER BY AdjustedPriceDifference DESC
    '''

    return query_to_dataframe(connection, query)

# 5. Individual Listing Details

def get_listing_details(connection, listing_id):

    query = '''
        SELECT
            l.*,
            h.host_name,
            h.host_is_superhost
        FROM listings l
        JOIN hosts h
            ON l.host_id = h.host_id
        WHERE l.listing_id = %s
    '''

    return query_to_dataframe(
        connection, query, (int(listing_id),)
    )

# 6. Individual Listing Benchmark

def get_listing_benchmark(connection, listing_id):

    query = '''
        WITH target AS (
            SELECT *
            FROM listings
            WHERE listing_id = %s
        ),

        comparables AS (
            SELECT
                l.listing_id,
                l.price,
                l.review_scores_rating,
                l.estimated_occupancy_l365d,
                l.estimated_revenue_l365d
            FROM listings l
            JOIN target t
                ON l.borough = t.borough
                AND l.neighbourhood = t.neighbourhood
                AND l.room_type = t.room_type
                AND l.accommodates = t.accommodates
            WHERE l.host_id <> t.host_id
        ),

        ranked_prices AS (
            SELECT
                listing_id,
                price,
                review_scores_rating,
                ROW_NUMBER() OVER (
                    ORDER BY price, listing_id
                ) AS PriceRank,
                COUNT(*) OVER () AS TotalComparables
            FROM comparables
            WHERE price > 0
        ),

        price_benchmark AS (
            SELECT
                COUNT(*) AS ComparableListings,
                AVG(price) AS AvgComparablePrice,
                AVG(CASE
                    WHEN PriceRank IN (
                        FLOOR((TotalComparables + 1) / 2),
                        FLOOR((TotalComparables + 2) / 2)
                    )
                    THEN price
                END) AS MedianComparablePrice,
                COUNT(review_scores_rating)
                    AS ComparablesWithRating,
                AVG(review_scores_rating)
                    AS AvgComparableRating
            FROM ranked_prices
        ),

        performance_benchmark AS (
            SELECT
                COUNT(*) AS TotalComparableListings,
                COUNT(estimated_occupancy_l365d)
                    AS ComparablesWithOccupancyEstimate,
                AVG(estimated_occupancy_l365d)
                    AS AvgComparableOccupancy,
                COUNT(estimated_revenue_l365d)
                    AS ComparablesWithRevenueEstimate,
                AVG(estimated_revenue_l365d)
                    AS AvgComparableRevenue
            FROM comparables
        )

        SELECT
            t.listing_id,
            t.listing_name,
            t.borough,
            t.neighbourhood,
            t.room_type,
            t.accommodates,
            t.price AS ListingPrice,
            p.ComparableListings,
            ROUND(p.AvgComparablePrice, 2)
                AS AvgComparablePrice,
            ROUND(p.MedianComparablePrice, 2)
                AS MedianComparablePrice,

            CASE
                WHEN t.price > 0
                    AND p.ComparableListings >= 20
                THEN ROUND(
                    t.price - p.MedianComparablePrice, 2
                )
            END AS PriceDifference,

            CASE
                WHEN t.price > 0
                    AND p.ComparableListings >= 20
                THEN ROUND(
                    (t.price - p.MedianComparablePrice)
                    * 100.0 /
                    NULLIF(p.MedianComparablePrice, 0), 2
                )
            END AS PriceDifferencePercentage,

            CASE
                WHEN t.price IS NULL OR t.price <= 0
                    THEN 'Price Unavailable'
                WHEN p.ComparableListings < 20
                    THEN 'Insufficient Comparables'
                WHEN t.price < p.MedianComparablePrice * 0.85
                    THEN 'Below Market Benchmark'
                WHEN t.price > p.MedianComparablePrice * 1.15
                    THEN 'Above Market Benchmark'
                ELSE 'Within Market Range'
            END AS PricePosition,

            t.review_scores_rating AS ListingRating,
            p.ComparablesWithRating,
            ROUND(p.AvgComparableRating, 2)
                AS AvgComparableRating,

            ROUND(t.review_scores_rating -
                p.AvgComparableRating, 2)
                AS RatingDifference,

            b.TotalComparableListings,

            t.estimated_occupancy_l365d
                AS ListingEstimatedOccupancy,

            b.ComparablesWithOccupancyEstimate,

            ROUND(b.AvgComparableOccupancy, 2)
                AS AvgComparableOccupancy,

            CASE
                WHEN b.ComparablesWithOccupancyEstimate >= 20
                THEN ROUND(
                    t.estimated_occupancy_l365d -
                    b.AvgComparableOccupancy, 2
                )
            END AS EstimatedOccupancyDifference,

            t.estimated_revenue_l365d
                AS ListingEstimatedRevenue,

            b.ComparablesWithRevenueEstimate,

            ROUND(b.AvgComparableRevenue, 2)
                AS AvgComparableRevenue,

            CASE
                WHEN b.ComparablesWithRevenueEstimate >= 20
                THEN ROUND(
                    t.estimated_revenue_l365d -
                    b.AvgComparableRevenue, 2
                )
            END AS EstimatedRevenueDifference,

            CASE
                WHEN t.estimated_revenue_l365d IS NULL
                    THEN 'Estimate Unavailable'
                WHEN b.ComparablesWithRevenueEstimate < 20
                    THEN 'Insufficient Comparables'
                WHEN t.estimated_revenue_l365d >
                    b.AvgComparableRevenue
                    THEN 'Above Comparable Average'
                WHEN t.estimated_revenue_l365d <
                    b.AvgComparableRevenue
                    THEN 'Below Comparable Average'
                ELSE 'At Comparable Average'
            END AS EstimatedRevenuePosition

        FROM target t
        CROSS JOIN price_benchmark p
        CROSS JOIN performance_benchmark b
    '''

    return query_to_dataframe(
        connection, query, (int(listing_id),)
    )

# 7. Sample Comparable Properties

def get_comparable_properties(connection, listing_id):

    query = '''
        SELECT
            l.listing_id,
            l.listing_name,
            l.neighbourhood,
            l.room_type,
            l.accommodates,
            l.price,
            l.review_scores_rating,
            l.number_of_reviews,
            l.listing_url
        FROM listings l
        JOIN listings t
            ON l.borough = t.borough
            AND l.neighbourhood = t.neighbourhood
            AND l.room_type = t.room_type
            AND l.accommodates = t.accommodates
        WHERE t.listing_id = %s
            AND l.host_id <> t.host_id
            AND l.price > 0
        ORDER BY
            CASE
                WHEN t.price > 0 THEN ABS(l.price - t.price)
                ELSE l.price
            END,
            l.listing_id
        LIMIT 10
    '''

    return query_to_dataframe(
        connection, query, (int(listing_id),)
    )

# 8. Local Testing and Validation

if __name__ == '__main__':

    password = os.environ.get('MYSQL_PASSWORD') or getpass(
        'Enter your local MySQL password: '
    )

    connection = connect_database(password)

    try:

        print('Connected to MySQL.')

        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 200)

        portfolio = get_host_portfolio(connection)
        superhost = get_superhost_performance(connection)
        amenities = get_amenity_price_analysis(connection)

        print('\nHost Portfolio:')
        print(portfolio.to_string(index=False))

        print('\nSuperhost Performance:')
        print(superhost.to_string(index=False))

        print('\nAmenity Price Analysis:')
        print(amenities.to_string(index=False))

        listing_id = 10452

        details = get_listing_details(connection, listing_id)
        benchmark = get_listing_benchmark(connection, listing_id)
        comparables = get_comparable_properties(
            connection, listing_id
        )

        print('\nSelected Listing:')
        print(details[
            ['listing_id', 'listing_name', 'price']
        ].to_string(index=False))

        print('\nIndividual Listing Benchmark:')
        print(benchmark.T.to_string(header=False))

        print('\nSample Comparable Properties:')
        print(comparables.to_string(index=False))

        insufficient = get_listing_benchmark(connection, 2539)

        print('\nInsufficient Comparables Test:')
        print(insufficient[
            ['listing_id', 'ComparableListings', 'PricePosition']
        ].to_string(index=False))

        assert len(portfolio) == 4
        assert len(superhost) == 2
        assert len(amenities) == 8
        assert len(details) == 1
        assert len(benchmark) == 1
        assert len(comparables) == 10

        assert int(benchmark['ComparableListings'].iloc[0]) == 463
        assert float(benchmark['MedianComparablePrice'].iloc[0]) == 98.43
        assert benchmark['PricePosition'].iloc[0] == \
            'Below Market Benchmark'

        assert int(benchmark['TotalComparableListings'].iloc[0]) == 689

        assert len(insufficient) == 1
        assert int(insufficient['ComparableListings'].iloc[0]) == 15
        assert insufficient['PricePosition'].iloc[0] == \
            'Insufficient Comparables'

        print('\nAll analytics validation checks passed.')
        print('Host Intelligence backend is ready.')

    finally:

        connection.close()