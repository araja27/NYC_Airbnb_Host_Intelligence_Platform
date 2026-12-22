USE airbnb_nyc;

-- 1. Table Record Counts

SELECT 'hosts' AS TableName, COUNT(*) AS TotalRecords FROM hosts
UNION ALL
SELECT 'listings', COUNT(*) FROM listings
UNION ALL
SELECT 'amenities', COUNT(*) FROM amenities
UNION ALL
SELECT 'listing_amenities', COUNT(*) FROM listing_amenities
UNION ALL
SELECT 'calendar', COUNT(*) FROM calendar
UNION ALL
SELECT 'reviews', COUNT(*) FROM reviews;

-- 2. Calendar Validation

SELECT
    COUNT(*) AS TotalRecords,
    COUNT(DISTINCT listing_id) AS UniqueListings,
    MIN(date) AS EarliestDate,
    MAX(date) AS LatestDate,
    SUM(available = 't') AS AvailableDays,
    SUM(available = 'f') AS UnavailableDays,
    SUM(minimum_nights IS NULL) AS MissingMinimumNights,
    SUM(maximum_nights IS NULL) AS MissingMaximumNights
FROM calendar;

-- 3. Review Validation

SELECT
    COUNT(*) AS TotalRecords,
    COUNT(DISTINCT review_id) AS UniqueReviews,
    COUNT(DISTINCT listing_id) AS UniqueListings,
    MIN(date) AS EarliestReview,
    MAX(date) AS LatestReview,
    SUM(comments IS NULL) AS MissingComments
FROM reviews;

-- 4. Foreign Key Validation

SELECT COUNT(*) AS InvalidCalendarListings
FROM calendar c
LEFT JOIN listings l
    ON c.listing_id = l.listing_id
WHERE l.listing_id IS NULL;

SELECT COUNT(*) AS InvalidReviewListings
FROM reviews r
LEFT JOIN listings l
    ON r.listing_id = l.listing_id
WHERE l.listing_id IS NULL;

-- 5. Database Storage Size

SELECT
    TABLE_NAME,
    ROUND(DATA_LENGTH / 1024 / 1024, 2) AS DataMB,
    ROUND(INDEX_LENGTH / 1024 / 1024, 2) AS IndexMB,
    ROUND((DATA_LENGTH + INDEX_LENGTH) / 1024 / 1024, 2) AS TotalMB
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'airbnb_nyc'
    AND TABLE_TYPE = 'BASE TABLE'
ORDER BY TotalMB DESC;

SELECT
    ROUND(SUM(DATA_LENGTH + INDEX_LENGTH) / 1024 / 1024 / 1024, 2)
        AS TotalDatabaseGB
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'airbnb_nyc'
    AND TABLE_TYPE = 'BASE TABLE';