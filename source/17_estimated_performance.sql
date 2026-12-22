USE airbnb_nyc;

-- 1. Estimated Performance Data Availability

SELECT
    COUNT(*) AS TotalListings,
    COUNT(estimated_occupancy_l365d)
        AS ListingsWithOccupancyEstimate,
    COUNT(estimated_revenue_l365d)
        AS ListingsWithRevenueEstimate,
    MIN(estimated_occupancy_l365d)
        AS MinEstimatedOccupancy,
    MAX(estimated_occupancy_l365d)
        AS MaxEstimatedOccupancy,
    MIN(estimated_revenue_l365d)
        AS MinEstimatedRevenue,
    MAX(estimated_revenue_l365d)
        AS MaxEstimatedRevenue,
    ROUND(AVG(estimated_occupancy_l365d), 2)
        AS AvgEstimatedOccupancy,
    ROUND(AVG(estimated_revenue_l365d), 2)
        AS AvgEstimatedRevenue
FROM listings;

-- 2. Estimated Performance by Host Portfolio Size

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
    COUNT(DISTINCT h.host_id) AS TotalHosts,
    COUNT(*) AS TotalListings,
    COUNT(l.estimated_occupancy_l365d)
        AS ListingsWithOccupancyEstimate,
    ROUND(AVG(l.estimated_occupancy_l365d), 2)
        AS AvgEstimatedOccupancy,
    COUNT(l.estimated_revenue_l365d)
        AS ListingsWithRevenueEstimate,
    ROUND(AVG(l.estimated_revenue_l365d), 2)
        AS AvgEstimatedRevenue,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    ROUND(AVG(l.review_scores_rating), 2)
        AS AvgReviewRating
FROM host_portfolio h
JOIN listings l
    ON h.host_id = l.host_id
GROUP BY h.PortfolioSize
ORDER BY MIN(h.ListingCount);

-- 3. Individual Listing Estimated Performance Benchmark

SET @ListingID = 10452;

WITH comparable_performance AS (
    SELECT
        COUNT(*) AS ComparableListings,
        COUNT(l.estimated_occupancy_l365d)
            AS ComparablesWithOccupancyEstimate,
        AVG(l.estimated_occupancy_l365d)
            AS AvgComparableOccupancy,
        COUNT(l.estimated_revenue_l365d)
            AS ComparablesWithRevenueEstimate,
        AVG(l.estimated_revenue_l365d)
            AS AvgComparableRevenue
    FROM listings l
    JOIN listings t
        ON l.borough = t.borough
        AND l.neighbourhood = t.neighbourhood
        AND l.room_type = t.room_type
        AND l.accommodates = t.accommodates
    WHERE t.listing_id = @ListingID
        AND l.host_id <> t.host_id
)

SELECT
    t.listing_id,
    t.listing_name,
    t.estimated_occupancy_l365d
        AS ListingEstimatedOccupancy,
    b.ComparableListings,
    b.ComparablesWithOccupancyEstimate,
    ROUND(b.AvgComparableOccupancy, 2)
        AS AvgComparableOccupancy,
    CASE
        WHEN b.ComparablesWithOccupancyEstimate >= 20
        THEN ROUND(t.estimated_occupancy_l365d -
            b.AvgComparableOccupancy, 2)
    END AS EstimatedOccupancyDifference,
    t.estimated_revenue_l365d
        AS ListingEstimatedRevenue,
    b.ComparablesWithRevenueEstimate,
    ROUND(b.AvgComparableRevenue, 2)
        AS AvgComparableRevenue,
    CASE
        WHEN b.ComparablesWithRevenueEstimate >= 20
        THEN ROUND(t.estimated_revenue_l365d -
            b.AvgComparableRevenue, 2)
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
FROM listings t
CROSS JOIN comparable_performance b
WHERE t.listing_id = @ListingID;