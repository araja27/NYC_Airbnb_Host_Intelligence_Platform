USE airbnb_dw;

-- Keep optional display text out of the listing dimension used by dashboard totals.
CREATE TABLE IF NOT EXISTS dim_listing_metadata (
    listing_key BIGINT PRIMARY KEY,
    description TEXT,
    listing_url TEXT,
    picture_url TEXT,
    CONSTRAINT fk_metadata_listing FOREIGN KEY (listing_key) REFERENCES dim_listing(listing_key)
) ENGINE=InnoDB;
