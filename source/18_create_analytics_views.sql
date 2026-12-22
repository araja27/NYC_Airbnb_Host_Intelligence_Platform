USE airbnb_nyc;

-- 1. Host Portfolio and Estimated Performance View

CREATE OR REPLACE VIEW vw_host_portfolio AS

WITH host_portfolio AS (
    SELECT
        host_id,
        COUNT(*) AS ListingCount,
        CASE
            WHEN COUNT(*) = 1 THEN '1 Listing'
            WHEN COUNT(*) BETWEEN 2 AND 5 THEN '2-5 Listings'
            WHEN COUNT(*) BETWEEN 6 AND 10 THEN '6-10 Listings'
            ELSE '11+ Listings'
        END AS PortfolioSize
    FROM listings
    GROUP BY host_id
)

SELECT
    h.PortfolioSize,
    MIN(h.ListingCount) AS PortfolioOrder,
    COUNT(DISTINCT h.host_id) AS TotalHosts,
    COUNT(*) AS TotalListings,
    ROUND(COUNT(DISTINCT h.host_id) * 100.0 /
        (SELECT COUNT(*) FROM hosts), 2)
        AS HostPercentage,
    ROUND(COUNT(*) * 100.0 /
        (SELECT COUNT(*) FROM listings), 2)
        AS ListingPercentage,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    COUNT(l.review_scores_rating) AS ListingsWithRating,
    ROUND(AVG(l.review_scores_rating), 2)
        AS AvgReviewRating,
    COUNT(l.estimated_occupancy_l365d)
        AS ListingsWithOccupancyEstimate,
    ROUND(AVG(l.estimated_occupancy_l365d), 2)
        AS AvgEstimatedOccupancy,
    COUNT(l.estimated_revenue_l365d)
        AS ListingsWithRevenueEstimate,
    ROUND(AVG(l.estimated_revenue_l365d), 2)
        AS AvgEstimatedRevenue
FROM host_portfolio h
JOIN listings l
    ON h.host_id = l.host_id
GROUP BY h.PortfolioSize;

-- 2. Superhost Performance View

CREATE OR REPLACE VIEW vw_superhost_performance AS

SELECT
    CASE
        WHEN h.host_is_superhost = 't' THEN 'Superhost'
        ELSE 'Non-Superhost'
    END AS HostType,
    COUNT(DISTINCT h.host_id) AS TotalHosts,
    COUNT(*) AS TotalListings,
    ROUND(COUNT(*) * 1.0 /
        COUNT(DISTINCT h.host_id), 2)
        AS AvgListingsPerHost,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    COUNT(l.review_scores_rating) AS ListingsWithRating,
    ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating,
    ROUND(AVG(l.number_of_reviews), 2) AS AvgReviewCount,
    ROUND(AVG(l.review_scores_accuracy), 2) AS AvgAccuracy,
    ROUND(AVG(l.review_scores_cleanliness), 2) AS AvgCleanliness,
    ROUND(AVG(l.review_scores_checkin), 2) AS AvgCheckin,
    ROUND(AVG(l.review_scores_communication), 2) AS AvgCommunication,
    ROUND(AVG(l.review_scores_location), 2) AS AvgLocation,
    ROUND(AVG(l.review_scores_value), 2) AS AvgValue
FROM hosts h
JOIN listings l
    ON h.host_id = l.host_id
WHERE h.host_is_superhost IN ('t', 'f')
GROUP BY HostType;

-- 3. Adjusted Amenity Pricing View

CREATE OR REPLACE VIEW vw_amenity_price_analysis AS

WITH amenity_segments AS (
    SELECT
        a.amenity_name,
        l.borough,
        l.room_type,
        l.accommodates,
        COUNT(CASE WHEN la.amenity_id IS NOT NULL
            THEN 1 END) AS ListingsWithAmenity,
        COUNT(CASE WHEN la.amenity_id IS NULL
            THEN 1 END) AS ListingsWithoutAmenity,
        AVG(CASE WHEN la.amenity_id IS NOT NULL
            THEN l.price END) AS AvgPriceWith,
        AVG(CASE WHEN la.amenity_id IS NULL
            THEN l.price END) AS AvgPriceWithout
    FROM amenities a
    CROSS JOIN listings l
    LEFT JOIN listing_amenities la
        ON a.amenity_id = la.amenity_id
        AND l.listing_id = la.listing_id
    WHERE a.amenity_name IN (
        'Wifi',
        'Kitchen',
        'Air conditioning',
        'Heating',
        'Washer',
        'Dryer',
        'Dedicated workspace',
        'Free parking on premises'
    )
        AND l.price > 0
        AND JSON_LENGTH(l.amenities) > 0
        AND l.borough IS NOT NULL
        AND l.room_type IS NOT NULL
        AND l.accommodates > 0
    GROUP BY
        a.amenity_name,
        l.borough,
        l.room_type,
        l.accommodates
    HAVING ListingsWithAmenity >= 20
        AND ListingsWithoutAmenity >= 20
)

SELECT
    amenity_name,
    COUNT(*) AS ComparableSegments,
    SUM(ListingsWithAmenity) AS ListingsWithAmenity,
    SUM(ListingsWithoutAmenity) AS ListingsWithoutAmenity,
    ROUND(
        SUM(
            (AvgPriceWith - AvgPriceWithout) *
            LEAST(ListingsWithAmenity, ListingsWithoutAmenity)
        ) /
        NULLIF(
            SUM(LEAST(ListingsWithAmenity, ListingsWithoutAmenity)),
            0
        ), 2
    ) AS AdjustedPriceDifference
FROM amenity_segments
GROUP BY amenity_name;

-- 4. Verify Analytics Views

SHOW FULL TABLES
WHERE Table_type = 'VIEW';

SELECT *
FROM vw_host_portfolio
ORDER BY PortfolioOrder;

SELECT *
FROM vw_superhost_performance
ORDER BY HostType DESC;

SELECT *
FROM vw_amenity_price_analysis
ORDER BY AdjustedPriceDifference DESC;