-- Bind listing_id as an exact integer and result_limit as a small positive integer.
-- The limit is for the display only. Use streamlit_listing_benchmark.sql for peer statistics.
WITH subject AS (
    SELECT host_id, borough, neighborhood, room_type, accommodates, listed_nightly_price
    FROM vw_listing_details
    WHERE listing_id = :listing_id
)
SELECT p.listing_id,
       p.listing_name,
       p.borough,
       p.neighborhood,
       p.room_type,
       p.property_type,
       p.accommodates,
       p.bedrooms,
       p.beds,
       p.listed_nightly_price,
       p.number_of_reviews,
       p.review_scores_rating
FROM subject s
JOIN vw_listing_details p
  ON p.borough = s.borough
 AND p.neighborhood = s.neighborhood
 AND p.room_type = s.room_type
 AND p.accommodates = s.accommodates
WHERE p.host_id <> s.host_id
  AND p.listed_nightly_price > 0
ORDER BY CASE WHEN s.listed_nightly_price > 0
              THEN ABS(p.listed_nightly_price - s.listed_nightly_price)
              ELSE p.listed_nightly_price END,
         p.listing_id
LIMIT :result_limit;
