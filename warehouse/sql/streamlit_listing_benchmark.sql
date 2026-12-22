-- Bind listing_id as an exact integer. Both cohorts match the same listing
-- characteristics. Price statistics use positive prices.
WITH listings AS (
    SELECT listing_id, listing_name, host_id, borough, neighborhood AS neighbourhood,
           room_type, accommodates, listed_nightly_price AS price,
           CAST(review_scores_rating AS DECIMAL(4, 2)) AS review_scores_rating,
           CAST(source_estimated_occupancy_l365d AS SIGNED) AS estimated_occupancy_l365d,
           source_estimated_revenue_l365d AS estimated_revenue_l365d
    FROM vw_listing_details
), target AS (
    SELECT * FROM listings WHERE listing_id = :listing_id
), comparables AS (
    SELECT l.listing_id, l.price, l.review_scores_rating,
           l.estimated_occupancy_l365d, l.estimated_revenue_l365d
    FROM listings l
    JOIN target t
      ON l.borough = t.borough
     AND l.neighbourhood = t.neighbourhood
     AND l.room_type = t.room_type
     AND l.accommodates = t.accommodates
    WHERE l.host_id <> t.host_id
), ranked_prices AS (
    SELECT price, review_scores_rating,
           ROW_NUMBER() OVER (ORDER BY price, listing_id) AS PriceRank,
           COUNT(*) OVER () AS TotalComparables
    FROM comparables
    WHERE price > 0
), price_benchmark AS (
    SELECT COUNT(*) AS ComparableListings,
           AVG(price) AS AvgComparablePrice,
           AVG(CASE WHEN PriceRank IN (FLOOR((TotalComparables + 1) / 2),
                                       FLOOR((TotalComparables + 2) / 2)) THEN price END)
               AS MedianComparablePrice,
           COUNT(review_scores_rating) AS ComparablesWithRating,
           AVG(review_scores_rating) AS AvgComparableRating
    FROM ranked_prices
), performance_benchmark AS (
    SELECT COUNT(*) AS TotalComparableListings,
           COUNT(estimated_occupancy_l365d) AS ComparablesWithOccupancyEstimate,
           AVG(estimated_occupancy_l365d) AS AvgComparableOccupancy,
           COUNT(estimated_revenue_l365d) AS ComparablesWithRevenueEstimate,
           AVG(estimated_revenue_l365d) AS AvgComparableRevenue
    FROM comparables
)
SELECT t.listing_id,
       t.listing_name,
       t.borough,
       t.neighbourhood,
       t.room_type,
       t.accommodates,
       t.price AS ListingPrice,
       p.ComparableListings,
       ROUND(p.AvgComparablePrice, 2) AS AvgComparablePrice,
       ROUND(p.MedianComparablePrice, 2) AS MedianComparablePrice,
       CASE WHEN t.price > 0 AND p.ComparableListings >= 20
            THEN ROUND(t.price - p.MedianComparablePrice, 2) END AS PriceDifference,
       CASE WHEN t.price > 0 AND p.ComparableListings >= 20
            THEN ROUND((t.price - p.MedianComparablePrice) * 100.0
                       / NULLIF(p.MedianComparablePrice, 0), 2) END AS PriceDifferencePercentage,
       CASE
           WHEN t.price IS NULL OR t.price <= 0 THEN 'Price Unavailable'
           WHEN p.ComparableListings < 20 THEN 'Insufficient Comparables'
           WHEN t.price < p.MedianComparablePrice * 0.85 THEN 'Below Market Benchmark'
           WHEN t.price > p.MedianComparablePrice * 1.15 THEN 'Above Market Benchmark'
           ELSE 'Within Market Range'
       END AS PricePosition,
       t.review_scores_rating AS ListingRating,
       p.ComparablesWithRating,
       ROUND(p.AvgComparableRating, 2) AS AvgComparableRating,
       ROUND(t.review_scores_rating - p.AvgComparableRating, 2) AS RatingDifference,
       b.TotalComparableListings,
       t.estimated_occupancy_l365d AS ListingEstimatedOccupancy,
       b.ComparablesWithOccupancyEstimate,
       ROUND(b.AvgComparableOccupancy, 2) AS AvgComparableOccupancy,
       CASE WHEN b.ComparablesWithOccupancyEstimate >= 20
            THEN ROUND(t.estimated_occupancy_l365d - b.AvgComparableOccupancy, 2) END
           AS EstimatedOccupancyDifference,
       t.estimated_revenue_l365d AS ListingEstimatedRevenue,
       b.ComparablesWithRevenueEstimate,
       ROUND(b.AvgComparableRevenue, 2) AS AvgComparableRevenue,
       CASE WHEN b.ComparablesWithRevenueEstimate >= 20
            THEN ROUND(t.estimated_revenue_l365d - b.AvgComparableRevenue, 2) END
           AS EstimatedRevenueDifference,
       CASE
           WHEN t.estimated_revenue_l365d IS NULL THEN 'Estimate Unavailable'
           WHEN b.ComparablesWithRevenueEstimate < 20 THEN 'Insufficient Comparables'
           WHEN t.estimated_revenue_l365d > b.AvgComparableRevenue THEN 'Above Comparable Average'
           WHEN t.estimated_revenue_l365d < b.AvgComparableRevenue THEN 'Below Comparable Average'
           ELSE 'At Comparable Average'
       END AS EstimatedRevenuePosition
FROM target t
CROSS JOIN price_benchmark p
CROSS JOIN performance_benchmark b;
