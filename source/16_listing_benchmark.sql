USE airbnb_nyc;

-- 1. Select Target Listing

SET @ListingID = 10452;

SELECT
    l.listing_id,
    l.listing_name,
    h.host_name,
    l.borough,
    l.neighbourhood,
    l.room_type,
    l.accommodates,
    l.price,
    l.review_scores_rating,
    l.number_of_reviews
FROM listings l
JOIN hosts h
    ON l.host_id = h.host_id
WHERE l.listing_id = @ListingID;

-- 2. Comparable Property Benchmark

WITH comparable_listings AS (
    SELECT
        l.listing_id,
        l.price,
        l.review_scores_rating
    FROM listings l
    JOIN listings t
        ON l.borough = t.borough
        AND l.neighbourhood = t.neighbourhood
        AND l.room_type = t.room_type
        AND l.accommodates = t.accommodates
    WHERE t.listing_id = @ListingID
        AND l.host_id <> t.host_id
        AND l.price > 0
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
    FROM comparable_listings
),

benchmark AS (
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
        COUNT(review_scores_rating) AS ComparablesWithRating,
        AVG(review_scores_rating) AS AvgComparableRating
    FROM ranked_prices
)

SELECT
    t.listing_id,
    t.listing_name,
    t.borough,
    t.neighbourhood,
    t.room_type,
    t.accommodates,
    t.price AS ListingPrice,
    b.ComparableListings,
    ROUND(b.AvgComparablePrice, 2) AS AvgComparablePrice,
    ROUND(b.MedianComparablePrice, 2) AS MedianComparablePrice,
    CASE
        WHEN t.price > 0 AND b.ComparableListings >= 20
        THEN ROUND(t.price - b.MedianComparablePrice, 2)
    END AS PriceDifference,
    CASE
        WHEN t.price > 0 AND b.ComparableListings >= 20
        THEN ROUND(
            (t.price - b.MedianComparablePrice) * 100.0 /
            NULLIF(b.MedianComparablePrice, 0), 2
        )
    END AS PriceDifferencePercentage,
    CASE
        WHEN t.price IS NULL OR t.price <= 0
            THEN 'Price Unavailable'
        WHEN b.ComparableListings < 20
            THEN 'Insufficient Comparables'
        WHEN t.price < b.MedianComparablePrice * 0.85
            THEN 'Below Market Benchmark'
        WHEN t.price > b.MedianComparablePrice * 1.15
            THEN 'Above Market Benchmark'
        ELSE 'Within Market Range'
    END AS PricePosition,
    t.review_scores_rating AS ListingRating,
    b.ComparablesWithRating,
    ROUND(b.AvgComparableRating, 2) AS AvgComparableRating,
    ROUND(t.review_scores_rating -
        b.AvgComparableRating, 2) AS RatingDifference
FROM listings t
CROSS JOIN benchmark b
WHERE t.listing_id = @ListingID;

-- 3. Sample Comparable Properties

SELECT
    l.listing_id,
    l.listing_name,
    l.neighbourhood,
    l.room_type,
    l.accommodates,
    l.price,
    l.review_scores_rating,
    l.number_of_reviews
FROM listings l
JOIN listings t
    ON l.borough = t.borough
    AND l.neighbourhood = t.neighbourhood
    AND l.room_type = t.room_type
    AND l.accommodates = t.accommodates
WHERE t.listing_id = @ListingID
    AND l.host_id <> t.host_id
    AND l.price > 0
ORDER BY
    ABS(l.price - t.price),
    l.listing_id
LIMIT 10;