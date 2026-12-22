USE airbnb_dw;

-- Preserve the source view's portfolio bands and output names.
CREATE OR REPLACE VIEW vw_host_portfolio AS
WITH portfolio AS (
    SELECT host_key,
           COUNT(*) AS ListingCount,
           CASE
               WHEN COUNT(*) = 1 THEN '1 Listing'
               WHEN COUNT(*) BETWEEN 2 AND 5 THEN '2-5 Listings'
               WHEN COUNT(*) BETWEEN 6 AND 10 THEN '6-10 Listings'
               ELSE '11+ Listings'
           END AS PortfolioSize
    FROM dim_listing
    GROUP BY host_key
)
SELECT p.PortfolioSize AS PortfolioSize,
       MIN(p.ListingCount) AS PortfolioOrder,
       COUNT(DISTINCT p.host_key) AS TotalHosts,
       COUNT(*) AS TotalListings,
       ROUND(COUNT(DISTINCT p.host_key) * 100.0 / (SELECT COUNT(*) FROM dim_host), 2) AS HostPercentage,
       ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM dim_listing), 2) AS ListingPercentage,
       COUNT(l.listed_nightly_price) AS ListingsWithPrice,
       ROUND(AVG(l.listed_nightly_price), 2) AS AvgNightlyPrice,
       COUNT(l.review_scores_rating) AS ListingsWithRating,
       ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating,
       COUNT(l.source_estimated_occupancy_l365d) AS ListingsWithOccupancyEstimate,
       ROUND(AVG(l.source_estimated_occupancy_l365d), 2) AS AvgEstimatedOccupancy,
       COUNT(l.source_estimated_revenue_l365d) AS ListingsWithRevenueEstimate,
       ROUND(AVG(l.source_estimated_revenue_l365d), 2) AS AvgEstimatedRevenue
FROM portfolio p
JOIN dim_listing l ON l.host_key = p.host_key
GROUP BY p.PortfolioSize;

-- Keep the detailed ratings at one row per listing before aggregating.
CREATE OR REPLACE VIEW vw_superhost_performance AS
SELECT CASE WHEN h.host_is_superhost = 1 THEN 'Superhost' ELSE 'Non-Superhost' END AS HostType,
       COUNT(DISTINCT h.host_key) AS TotalHosts,
       COUNT(*) AS TotalListings,
       ROUND(COUNT(*) * 1.0 / COUNT(DISTINCT h.host_key), 2) AS AvgListingsPerHost,
       COUNT(l.listed_nightly_price) AS ListingsWithPrice,
       ROUND(AVG(l.listed_nightly_price), 2) AS AvgNightlyPrice,
       COUNT(l.review_scores_rating) AS ListingsWithRating,
       ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating,
       ROUND(AVG(l.number_of_reviews), 2) AS AvgReviewCount,
       ROUND(AVG(r.review_scores_accuracy), 2) AS AvgAccuracy,
       ROUND(AVG(r.review_scores_cleanliness), 2) AS AvgCleanliness,
       ROUND(AVG(r.review_scores_checkin), 2) AS AvgCheckin,
       ROUND(AVG(r.review_scores_communication), 2) AS AvgCommunication,
       ROUND(AVG(r.review_scores_location), 2) AS AvgLocation,
       ROUND(AVG(r.review_scores_value), 2) AS AvgValue
FROM dim_host h
JOIN dim_listing l ON l.host_key = h.host_key
JOIN dim_listing_rating r ON r.listing_key = l.listing_key
WHERE h.host_is_superhost IN (0, 1)
GROUP BY HostType;

-- For each amenity, compare eligible listings in the same borough, room type,
-- and guest capacity. Weight each price difference by the smaller group.
CREATE OR REPLACE VIEW vw_amenity_price_analysis AS
WITH target_amenities AS (
    SELECT 'Wifi' AS amenity_name
    UNION ALL SELECT 'Kitchen'
    UNION ALL SELECT 'Air conditioning'
    UNION ALL SELECT 'Heating'
    UNION ALL SELECT 'Washer'
    UNION ALL SELECT 'Dryer'
    UNION ALL SELECT 'Dedicated workspace'
    UNION ALL SELECT 'Free parking on premises'
), eligible AS (
    SELECT a.amenity_name, n.borough, l.room_type, l.accommodates,
           l.listed_nightly_price,
           JSON_CONTAINS(l.amenities_json, JSON_QUOTE(a.amenity_name)) AS has_amenity
    FROM target_amenities a
    CROSS JOIN dim_listing l
    JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
    WHERE l.listed_nightly_price > 0
      AND JSON_LENGTH(l.amenities_json) > 0
      AND n.borough IS NOT NULL
      AND l.room_type IS NOT NULL
      AND l.accommodates > 0
), amenity_segments AS (
    SELECT amenity_name, borough, room_type, accommodates,
           COUNT(CASE WHEN has_amenity = 1 THEN 1 END) AS ListingsWithAmenity,
           COUNT(CASE WHEN has_amenity = 0 THEN 1 END) AS ListingsWithoutAmenity,
           AVG(CASE WHEN has_amenity = 1 THEN listed_nightly_price END) AS AvgPriceWith,
           AVG(CASE WHEN has_amenity = 0 THEN listed_nightly_price END) AS AvgPriceWithout
    FROM eligible
    GROUP BY amenity_name, borough, room_type, accommodates
    HAVING ListingsWithAmenity >= 20 AND ListingsWithoutAmenity >= 20
)
SELECT amenity_name,
       COUNT(*) AS ComparableSegments,
       SUM(ListingsWithAmenity) AS ListingsWithAmenity,
       SUM(ListingsWithoutAmenity) AS ListingsWithoutAmenity,
       ROUND(
           SUM((AvgPriceWith - AvgPriceWithout) * LEAST(ListingsWithAmenity, ListingsWithoutAmenity))
           / NULLIF(SUM(LEAST(ListingsWithAmenity, ListingsWithoutAmenity)), 0), 2
       ) AS AdjustedPriceDifference
FROM amenity_segments
GROUP BY amenity_name;
