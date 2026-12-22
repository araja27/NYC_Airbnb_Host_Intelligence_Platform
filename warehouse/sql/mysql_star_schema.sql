CREATE DATABASE IF NOT EXISTS airbnb_dw
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE airbnb_dw;

-- Load the four lookup tables first. The fact tables reference their keys.
CREATE TABLE IF NOT EXISTS dim_date (
    date_key INT PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    calendar_year SMALLINT NOT NULL,
    calendar_quarter TINYINT NOT NULL,
    calendar_month TINYINT NOT NULL,
    month_name VARCHAR(12) NOT NULL,
    week_of_year TINYINT NOT NULL,
    day_of_month TINYINT NOT NULL,
    day_of_week TINYINT NOT NULL,
    day_name VARCHAR(12) NOT NULL,
    is_weekend BOOLEAN NOT NULL,
    INDEX idx_dim_date_year_month (calendar_year, calendar_month)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_neighborhood (
    neighborhood_key INT PRIMARY KEY,
    borough VARCHAR(100),
    neighborhood VARCHAR(150) NOT NULL,
    UNIQUE KEY uk_neighborhood (borough, neighborhood)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_host (
    host_key BIGINT PRIMARY KEY,
    host_id BIGINT NOT NULL UNIQUE,
    host_name VARCHAR(255),
    host_location TEXT,
    host_since DATE,
    host_is_superhost BOOLEAN,
    host_identity_verified BOOLEAN,
    host_listings_count INT,
    nyc_listing_count INT NOT NULL,
    host_total_listings_count INT,
    last_scraped DATE,
    INDEX idx_dim_host_superhost (host_is_superhost)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS dim_listing (
    listing_key BIGINT PRIMARY KEY,
    listing_id BIGINT NOT NULL UNIQUE,
    host_key BIGINT,
    neighborhood_key INT,
    listing_name TEXT,
    property_type VARCHAR(150),
    room_type VARCHAR(100),
    accommodates INT,
    bathrooms DECIMAL(6,2),
    bedrooms DECIMAL(6,2),
    beds DECIMAL(6,2),
    latitude DECIMAL(10,7),
    longitude DECIMAL(10,7),
    amenities_json JSON,
    listed_nightly_price DECIMAL(12,2),
    minimum_nights INT,
    maximum_nights INT,
    instant_bookable BOOLEAN,
    number_of_reviews INT,
    review_scores_rating DECIMAL(6,3),
    source_estimated_occupancy_l365d DECIMAL(12,4),
    source_estimated_revenue_l365d DECIMAL(14,2),
    last_scraped DATE,
    CONSTRAINT fk_listing_host FOREIGN KEY (host_key) REFERENCES dim_host(host_key),
    CONSTRAINT fk_listing_neighborhood FOREIGN KEY (neighborhood_key)
        REFERENCES dim_neighborhood(neighborhood_key),
    INDEX idx_listing_host (host_key),
    INDEX idx_listing_neighborhood (neighborhood_key),
    INDEX idx_listing_room_type (room_type)
) ENGINE=InnoDB;

-- One calendar row per listing per date.
CREATE TABLE IF NOT EXISTS fact_availability (
    listing_key BIGINT NOT NULL,
    date_key INT NOT NULL,
    available_flag BOOLEAN,
    unavailable_or_blocked_flag BOOLEAN,
    minimum_nights INT,
    maximum_nights INT,
    nightly_price_proxy DECIMAL(12,2),
    stay_restriction_inconsistent BOOLEAN,
    estimated_revenue_upper_bound DECIMAL(12,2),
    occupancy_proxy_method VARCHAR(64) NOT NULL,
    PRIMARY KEY (listing_key, date_key),
    CONSTRAINT fk_availability_listing FOREIGN KEY (listing_key)
        REFERENCES dim_listing(listing_key),
    CONSTRAINT fk_availability_date FOREIGN KEY (date_key)
        REFERENCES dim_date(date_key),
    INDEX idx_availability_date (date_key),
    INDEX idx_availability_flags (available_flag, unavailable_or_blocked_flag)
) ENGINE=InnoDB;

-- One row per listing per review date, even when multiple reviews arrived.
CREATE TABLE IF NOT EXISTS fact_review_daily (
    listing_key BIGINT NOT NULL,
    date_key INT NOT NULL,
    review_count INT NOT NULL,
    review_character_count BIGINT,
    PRIMARY KEY (listing_key, date_key),
    CONSTRAINT fk_review_listing FOREIGN KEY (listing_key)
        REFERENCES dim_listing(listing_key),
    CONSTRAINT fk_review_date FOREIGN KEY (date_key)
        REFERENCES dim_date(date_key),
    INDEX idx_review_date (date_key)
) ENGINE=InnoDB;


