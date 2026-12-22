USE airbnb_nyc;

-- 1. Overall Superhost Performance Comparison

SELECT
    CASE
        WHEN h.host_is_superhost = 't' THEN 'Superhost'
        ELSE 'Non-Superhost'
    END AS HostType,
    COUNT(DISTINCT h.host_id) AS TotalHosts,
    COUNT(*) AS TotalListings,
    ROUND(COUNT(*) * 1.0 /
        COUNT(DISTINCT h.host_id), 2) AS AvgListingsPerHost,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    COUNT(l.review_scores_rating) AS ListingsWithRating,
    ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating,
    ROUND(AVG(l.number_of_reviews), 2) AS AvgReviewCount
FROM hosts h
JOIN listings l
    ON h.host_id = l.host_id
WHERE h.host_is_superhost IN ('t', 'f')
GROUP BY HostType
ORDER BY HostType DESC;

-- 2. Detailed Review Rating Comparison

SELECT
    CASE
        WHEN h.host_is_superhost = 't' THEN 'Superhost'
        ELSE 'Non-Superhost'
    END AS HostType,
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
GROUP BY HostType
ORDER BY HostType DESC;

-- 3. Superhost Performance by Borough and Room Type

SELECT
    l.borough,
    l.room_type,
    CASE
        WHEN h.host_is_superhost = 't' THEN 'Superhost'
        ELSE 'Non-Superhost'
    END AS HostType,
    COUNT(*) AS TotalListings,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    COUNT(l.review_scores_rating) AS ListingsWithRating,
    ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating
FROM hosts h
JOIN listings l
    ON h.host_id = l.host_id
WHERE h.host_is_superhost IN ('t', 'f')
GROUP BY
    l.borough,
    l.room_type,
    HostType
ORDER BY
    l.borough,
    l.room_type,
    HostType DESC;

-- 4. Detailed Rating Data Availability

SELECT
    CASE
        WHEN h.host_is_superhost = 't' THEN 'Superhost'
        ELSE 'Non-Superhost'
    END AS HostType,
    COUNT(*) AS TotalListings,
    COUNT(l.review_scores_accuracy) AS AccuracyCount,
    COUNT(l.review_scores_cleanliness) AS CleanlinessCount,
    COUNT(l.review_scores_checkin) AS CheckinCount,
    COUNT(l.review_scores_communication) AS CommunicationCount,
    COUNT(l.review_scores_location) AS LocationCount,
    COUNT(l.review_scores_value) AS ValueCount
FROM hosts h
JOIN listings l
    ON h.host_id = l.host_id
WHERE h.host_is_superhost IN ('t', 'f')
GROUP BY HostType
ORDER BY HostType DESC;