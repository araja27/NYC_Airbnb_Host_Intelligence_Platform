USE airbnb_dw;

-- One row per listing from the same staged snapshot as dim_listing.
CREATE TABLE IF NOT EXISTS dim_listing_rating (
    listing_key BIGINT PRIMARY KEY,
    review_scores_accuracy DECIMAL(4,2),
    review_scores_cleanliness DECIMAL(4,2),
    review_scores_checkin DECIMAL(4,2),
    review_scores_communication DECIMAL(4,2),
    review_scores_location DECIMAL(4,2),
    review_scores_value DECIMAL(4,2),
    CONSTRAINT fk_rating_listing FOREIGN KEY (listing_key) REFERENCES dim_listing(listing_key)
) ENGINE=InnoDB;
