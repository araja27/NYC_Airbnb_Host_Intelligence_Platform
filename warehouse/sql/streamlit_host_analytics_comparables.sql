-- Match get_comparable_properties, including its column names and ten-row cap.
SELECT l.listing_id,
       l.listing_name,
       l.neighborhood AS neighbourhood,
       l.room_type,
       l.accommodates,
       l.listed_nightly_price AS price,
       CAST(l.review_scores_rating AS DECIMAL(4, 2)) AS review_scores_rating,
       l.number_of_reviews,
       l.listing_url
FROM vw_listing_details l
JOIN vw_listing_details t
  ON l.borough = t.borough
 AND l.neighborhood = t.neighborhood
 AND l.room_type = t.room_type
 AND l.accommodates = t.accommodates
WHERE t.listing_id = :listing_id
  AND l.host_id <> t.host_id
  AND l.listed_nightly_price > 0
ORDER BY CASE WHEN t.listed_nightly_price > 0
              THEN ABS(l.listed_nightly_price - t.listed_nightly_price)
              ELSE l.listed_nightly_price END,
         l.listing_id
LIMIT 10;
