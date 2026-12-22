USE airbnb_nyc;

-- 1. Overall Host Portfolio Summary

SELECT
    COUNT(*) AS TotalHosts,
    SUM(ListingCount) AS TotalListings,
    ROUND(AVG(ListingCount), 2) AS AvgListingsPerHost,
    MAX(ListingCount) AS MaxListingsPerHost,
    SUM(CASE WHEN ListingCount = 1 THEN 1 ELSE 0 END)
        AS SingleListingHosts,
    SUM(CASE WHEN ListingCount > 1 THEN 1 ELSE 0 END)
        AS MultiListingHosts
FROM (
    SELECT
        host_id,
        COUNT(*) AS ListingCount
    FROM listings
    GROUP BY host_id
) h;

-- 2. Host Portfolio Segmentation

SELECT
    PortfolioSize,
    COUNT(*) AS TotalHosts,
    SUM(ListingCount) AS TotalListings,
    ROUND(COUNT(*) * 100.0 /
        (SELECT COUNT(*) FROM hosts), 2)
        AS HostPercentage,
    ROUND(SUM(ListingCount) * 100.0 /
        (SELECT COUNT(*) FROM listings), 2)
        AS ListingPercentage
FROM (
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
) h
GROUP BY PortfolioSize
ORDER BY MIN(ListingCount);

-- 3. Top 10 Hosts by NYC Listing Count

SELECT
    h.host_id,
    h.host_name,
    COUNT(*) AS NYCListingCount,
    h.host_listings_count AS SourceListingCount,
    COUNT(DISTINCT l.borough) AS TotalBoroughs,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    ROUND(AVG(l.review_scores_rating), 2)
        AS AvgReviewRating
FROM hosts h
JOIN listings l
    ON h.host_id = l.host_id
GROUP BY
    h.host_id,
    h.host_name,
    h.host_listings_count
ORDER BY
    NYCListingCount DESC,
    h.host_id
LIMIT 10;

-- 4. Top 10 Host Market Share

SELECT
    SUM(ListingCount) AS Top10HostListings,
    (SELECT COUNT(*) FROM listings) AS TotalListings,
    ROUND(SUM(ListingCount) * 100.0 /
        (SELECT COUNT(*) FROM listings), 2)
        AS Top10HostMarketShare
FROM (
    SELECT
        host_id,
        COUNT(*) AS ListingCount
    FROM listings
    GROUP BY host_id
    ORDER BY ListingCount DESC, host_id
    LIMIT 10
) h;

-- 5. Superhost Data Availability

SELECT
    host_is_superhost,
    COUNT(*) AS TotalHosts
FROM hosts
GROUP BY host_is_superhost;