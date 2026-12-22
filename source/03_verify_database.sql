USE airbnb_nyc;

-- 1. Row counts for real-data tables

SELECT 'hosts' AS table_name, COUNT(*) AS row_count
FROM hosts

UNION ALL

SELECT 'listings', COUNT(*)
FROM listings;

-- 2. Verify host-listing relationships

SELECT
    l.listing_id,
    l.listing_name,
    h.host_name,
    l.borough,
    l.neighbourhood,
    l.room_type,
    l.price
FROM listings l
JOIN hosts h
    ON l.host_id = h.host_id
ORDER BY
    l.listing_id
LIMIT 10;

-- 3. Listing and pricing summary by borough

SELECT
    borough,
    COUNT(*) AS TotalListings,
    COUNT(DISTINCT host_id) AS UniqueHosts,
    COUNT(price) AS ListingsWithPrice,
    ROUND(AVG(price), 2) AS AvgNightlyPrice
FROM listings
GROUP BY
    borough
ORDER BY
    TotalListings DESC;

-- 4. Top 10 neighborhoods by listing count

SELECT
    borough,
    neighbourhood,
    COUNT(*) AS TotalListings,
    ROUND(AVG(price), 2) AS AvgNightlyPrice
FROM listings
GROUP BY
    borough,
    neighbourhood
ORDER BY
    TotalListings DESC
LIMIT 10;

-- 5. Data quality checks

SELECT
    COUNT(*) AS TotalListings,
    COUNT(DISTINCT listing_id) AS UniqueListings,
    SUM(CASE WHEN price IS NULL THEN 1 ELSE 0 END) AS MissingPrices
FROM listings;

-- 6. Verify no listings have an invalid host

SELECT
    COUNT(*) AS InvalidHostListings
FROM listings l
LEFT JOIN hosts h
    ON l.host_id = h.host_id
WHERE h.host_id IS NULL;