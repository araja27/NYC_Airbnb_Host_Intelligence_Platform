USE airbnb_dw;

-- Keep one row per neighborhood and month. Unavailable dates include host blocks.
CREATE OR REPLACE VIEW vw_neighborhood_kpis AS
SELECT
    n.borough,
    n.neighborhood,
    d.calendar_year,
    d.calendar_month,
    COUNT(*) AS listing_nights,
    COUNT(DISTINCT f.listing_key) AS active_listings,
    AVG(f.nightly_price_proxy) AS average_listed_nightly_price,
    AVG(f.unavailable_or_blocked_flag)
        AS estimated_occupancy_proxy,
    SUM(f.estimated_revenue_upper_bound) AS estimated_revenue_upper_bound
FROM fact_availability f
JOIN dim_listing l ON l.listing_key = f.listing_key
JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
JOIN dim_date d ON d.date_key = f.date_key
GROUP BY n.borough, n.neighborhood, d.calendar_year, d.calendar_month;

-- Compare each priced listing with at least 30 other priced listings in the
-- same neighborhood and room type. Keep the group mean for older dashboards.
CREATE OR REPLACE VIEW vw_listing_price_comparison AS
WITH ranked AS (
    SELECT listing_key, listing_name, neighborhood_key, room_type, listed_nightly_price,
           ROW_NUMBER() OVER (
               PARTITION BY neighborhood_key, room_type ORDER BY listed_nightly_price, listing_key
           ) AS price_rank,
           COUNT(*) OVER (PARTITION BY neighborhood_key, room_type) AS group_size,
           AVG(listed_nightly_price) OVER (
               PARTITION BY neighborhood_key, room_type
           ) AS comparable_average_price
    FROM dim_listing
    WHERE listed_nightly_price IS NOT NULL
),
peer_ranks AS (
    SELECT ranked.*,
           group_size DIV 2 AS lower_rank,
           (group_size + 1) DIV 2 AS upper_rank
    FROM ranked
),
benchmarks AS (
    -- The peer list omits the listing itself. Shift each middle rank by one
    -- when skipping the listing would move that position in the original list.
    SELECT p.*, (lo.listed_nightly_price + hi.listed_nightly_price) / 2 AS comparable_median_price
    FROM peer_ranks p
    LEFT JOIN ranked lo
      ON p.group_size >= 31 AND lo.neighborhood_key = p.neighborhood_key
     AND lo.room_type = p.room_type
     AND lo.price_rank = p.lower_rank + (p.price_rank <= p.lower_rank)
    LEFT JOIN ranked hi
      ON p.group_size >= 31 AND hi.neighborhood_key = p.neighborhood_key
     AND hi.room_type = p.room_type
     AND hi.price_rank = p.upper_rank + (p.price_rank <= p.upper_rank)
)
SELECT
    l.listing_key,
    l.listing_name,
    n.borough,
    n.neighborhood,
    l.room_type,
    l.listed_nightly_price,
    l.comparable_average_price,
    l.listed_nightly_price - l.comparable_median_price AS price_gap,
    CASE
        WHEN l.comparable_median_price IS NULL THEN 'insufficient_priced_peers'
        WHEN l.listed_nightly_price < 0.85 * l.comparable_median_price THEN 'below_peer_median_range'
        WHEN l.listed_nightly_price > 1.15 * l.comparable_median_price THEN 'above_peer_median_range'
        ELSE 'within_peer_median_range'
    END AS price_position,
    CASE WHEN l.neighborhood_key IS NULL OR l.room_type IS NULL THEN 0
         ELSE l.group_size - 1 END AS comparable_peer_count,
    l.comparable_median_price
FROM benchmarks l
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key;

-- Count each host's listings across NYC before splitting the result by borough.
CREATE OR REPLACE VIEW vw_host_concentration AS
SELECT
    n.borough,
    COUNT(DISTINCT l.host_key) AS hosts,
    COUNT(*) AS listings,
    SUM(CASE WHEN hc.observed_listing_count > 1 THEN 1 ELSE 0 END)
        AS listings_from_multi_listing_hosts,
    AVG(CASE WHEN hc.observed_listing_count > 1 THEN 1.0 ELSE 0.0 END)
        AS multi_listing_host_share
FROM dim_listing l
JOIN (
    SELECT host_key, COUNT(*) AS observed_listing_count
    FROM dim_listing
    GROUP BY host_key
) hc ON hc.host_key = l.host_key
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
GROUP BY n.borough;

-- Group calendar dates by month and room type for the dashboard trend.
CREATE OR REPLACE VIEW vw_monthly_price_occupancy AS
SELECT
    d.calendar_year,
    d.calendar_month,
    l.room_type,
    AVG(f.nightly_price_proxy) AS average_listed_nightly_price,
    AVG(f.unavailable_or_blocked_flag)
        AS estimated_occupancy_proxy,
    SUM(f.estimated_revenue_upper_bound) AS estimated_revenue_upper_bound
FROM fact_availability f
JOIN dim_listing l ON l.listing_key = f.listing_key
JOIN dim_date d ON d.date_key = f.date_key
GROUP BY d.calendar_year, d.calendar_month, l.room_type;

-- Keep reviews separate from calendar rows so the totals do not multiply.
CREATE OR REPLACE VIEW vw_monthly_review_activity AS
SELECT
    d.calendar_year,
    d.calendar_month,
    n.borough,
    n.neighborhood,
    SUM(f.review_count) AS review_count,
    COUNT(DISTINCT f.listing_key) AS reviewed_listings
FROM fact_review_daily f
JOIN dim_date d ON d.date_key = f.date_key
JOIN dim_listing l ON l.listing_key = f.listing_key
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
GROUP BY d.calendar_year, d.calendar_month, n.borough, n.neighborhood;

-- Use one row per listing so the market averages do not weight listings by calendar days.
CREATE OR REPLACE VIEW vw_listing_market_by_borough_room AS
SELECT
    n.borough,
    l.room_type,
    COUNT(*) AS listing_count,
    COUNT(l.listed_nightly_price) AS priced_listing_count,
    AVG(l.listed_nightly_price) AS average_listed_nightly_price,
    COUNT(l.review_scores_rating) AS rated_listing_count,
    AVG(l.review_scores_rating) AS average_review_rating,
    COUNT(l.source_estimated_occupancy_l365d) AS occupancy_estimate_listing_count,
    AVG(l.source_estimated_occupancy_l365d) AS average_estimated_occupied_nights_l365d,
    COUNT(l.source_estimated_revenue_l365d) AS revenue_estimate_listing_count,
    AVG(l.source_estimated_revenue_l365d) AS average_estimated_revenue_l365d
FROM dim_listing l
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
GROUP BY n.borough, l.room_type;

-- Keep the catalog at one row per listing, including listings with no price.
CREATE OR REPLACE VIEW vw_listing_catalog AS
SELECT l.listing_id,
       l.listing_name,
       h.host_id,
       n.borough,
       n.neighborhood,
       l.latitude,
       l.longitude,
       l.room_type,
       l.property_type,
       l.accommodates,
       l.bathrooms,
       l.bedrooms,
       l.beds,
       l.amenities_json,
       l.listed_nightly_price,
       l.minimum_nights,
       l.maximum_nights,
       l.instant_bookable,
       l.number_of_reviews,
       l.review_scores_rating,
       l.last_scraped
FROM dim_listing l
LEFT JOIN dim_host h ON h.host_key = l.host_key
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key;
