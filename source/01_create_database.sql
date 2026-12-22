CREATE DATABASE IF NOT EXISTS airbnb_nyc;
USE airbnb_nyc;

-- 1. Hosts

CREATE TABLE IF NOT EXISTS hosts (
    host_id BIGINT PRIMARY KEY,
    host_name VARCHAR(255),
    host_location VARCHAR(255),
    host_is_superhost CHAR(1),
    host_identity_verified CHAR(1)
);

-- 2. Listings

CREATE TABLE IF NOT EXISTS listings (
    listing_id BIGINT PRIMARY KEY,
    host_id BIGINT NOT NULL,
    listing_name VARCHAR(500),
    neighbourhood VARCHAR(255),
    borough VARCHAR(100),
    property_type VARCHAR(255),
    room_type VARCHAR(100),
    latitude DECIMAL(10,7),
    longitude DECIMAL(10,7),
    accommodates INT,
    bedrooms DECIMAL(6,2),
    beds DECIMAL(6,2),
    price DECIMAL(12,2),
    minimum_nights INT,
    maximum_nights BIGINT,
    number_of_reviews INT,
    review_scores_rating DECIMAL(4,2),
    availability_365 INT,
    estimated_occupancy_l365d INT,
    estimated_revenue_l365d DECIMAL(14,2),

    CONSTRAINT fk_listing_host
        FOREIGN KEY (host_id)
        REFERENCES hosts(host_id),

    INDEX idx_listing_borough_neighbourhood
        (borough, neighbourhood),

    INDEX idx_listing_room_type
        (room_type)
);

-- 3. Verification

SHOW TABLES;

SELECT COUNT(*) AS HostRows
FROM hosts;

SELECT COUNT(*) AS ListingRows
FROM listings;