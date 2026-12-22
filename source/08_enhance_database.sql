USE airbnb_nyc;

-- 1. Enhance Hosts

ALTER TABLE hosts
    ADD COLUMN host_listings_count INT;

-- 2. Enhance Listings

ALTER TABLE listings
    ADD COLUMN bathrooms_text VARCHAR(255),
    ADD COLUMN description LONGTEXT,
    ADD COLUMN amenities LONGTEXT,
    ADD COLUMN license VARCHAR(255),
    ADD COLUMN review_scores_accuracy DECIMAL(4,2),
    ADD COLUMN review_scores_cleanliness DECIMAL(4,2),
    ADD COLUMN review_scores_checkin DECIMAL(4,2),
    ADD COLUMN review_scores_communication DECIMAL(4,2),
    ADD COLUMN review_scores_location DECIMAL(4,2),
    ADD COLUMN review_scores_value DECIMAL(4,2),
    ADD COLUMN first_review DATE,
    ADD COLUMN last_review DATE,
    ADD COLUMN listing_url TEXT,
    ADD COLUMN picture_url TEXT;

-- 3. Verify Updated Tables

DESCRIBE hosts;

DESCRIBE listings;

SELECT COUNT(*) AS HostRows
FROM hosts;

SELECT COUNT(*) AS ListingRows
FROM listings;