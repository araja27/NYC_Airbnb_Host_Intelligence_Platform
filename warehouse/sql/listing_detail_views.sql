USE airbnb_dw;

-- Start with listings so missing prices, text or ratings never hide a listing.
CREATE OR REPLACE VIEW vw_listing_details AS
SELECT l.listing_id,
       l.listing_name,
       n.borough,
       n.neighborhood,
       l.property_type,
       l.room_type,
       l.latitude,
       l.longitude,
       l.accommodates,
       l.bedrooms,
       l.beds,
       l.listed_nightly_price,
       h.host_id,
       h.host_name,
       h.host_is_superhost,
       m.description,
       l.amenities_json,
       l.number_of_reviews,
       l.review_scores_rating,
       r.review_scores_accuracy,
       r.review_scores_cleanliness,
       r.review_scores_checkin,
       r.review_scores_communication,
       r.review_scores_location,
       r.review_scores_value,
       l.source_estimated_occupancy_l365d,
       l.source_estimated_revenue_l365d,
       m.listing_url,
       m.picture_url
FROM dim_listing l
LEFT JOIN dim_neighborhood n ON n.neighborhood_key = l.neighborhood_key
LEFT JOIN dim_host h ON h.host_key = l.host_key
LEFT JOIN dim_listing_rating r ON r.listing_key = l.listing_key
LEFT JOIN dim_listing_metadata m ON m.listing_key = l.listing_key;
