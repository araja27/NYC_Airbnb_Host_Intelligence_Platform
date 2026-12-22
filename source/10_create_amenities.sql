USE airbnb_nyc;

-- 1. Create Amenities Table

CREATE TABLE IF NOT EXISTS amenities (
    amenity_id INT AUTO_INCREMENT PRIMARY KEY,
    amenity_name VARCHAR(512)
        CHARACTER SET utf8mb4
        COLLATE utf8mb4_bin NOT NULL UNIQUE
);

-- 2. Create Listing Amenities Junction Table

CREATE TABLE IF NOT EXISTS listing_amenities (
    listing_id BIGINT NOT NULL,
    amenity_id INT NOT NULL,

    PRIMARY KEY (listing_id, amenity_id),

    CONSTRAINT fk_amenity_listing
        FOREIGN KEY (listing_id)
        REFERENCES listings(listing_id),

    CONSTRAINT fk_listing_amenity
        FOREIGN KEY (amenity_id)
        REFERENCES amenities(amenity_id)
);

-- 3. Verify Tables

SHOW TABLES;

DESCRIBE amenities;

DESCRIBE listing_amenities;

SELECT COUNT(*) AS AmenityRows
FROM amenities;

SELECT COUNT(*) AS ListingAmenityRows
FROM listing_amenities;