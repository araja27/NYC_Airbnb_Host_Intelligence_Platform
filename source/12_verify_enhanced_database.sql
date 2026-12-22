USE airbnb_nyc;

-- 1. Verify Row Counts

SELECT 'hosts' AS table_name, COUNT(*) AS row_count
FROM hosts

UNION ALL

SELECT 'listings', COUNT(*)
FROM listings

UNION ALL

SELECT 'amenities', COUNT(*)
FROM amenities

UNION ALL

SELECT 'listing_amenities', COUNT(*)
FROM listing_amenities;

-- 2. Verify Host-Listing Relationships

SELECT
    COUNT(*) AS InvalidHostListings
FROM listings l
LEFT JOIN hosts h
    ON l.host_id = h.host_id
WHERE h.host_id IS NULL;

-- 3. Verify Listing-Amenity Relationships

SELECT
    COUNT(*) AS InvalidListingAmenities
FROM listing_amenities la
LEFT JOIN listings l
    ON la.listing_id = l.listing_id
LEFT JOIN amenities a
    ON la.amenity_id = a.amenity_id
WHERE l.listing_id IS NULL
    OR a.amenity_id IS NULL;

-- 4. Verify Listings With and Without Amenities

SELECT
    COUNT(DISTINCT l.listing_id) AS TotalListings,
    COUNT(DISTINCT la.listing_id) AS ListingsWithAmenities,
    COUNT(DISTINCT l.listing_id)
        - COUNT(DISTINCT la.listing_id)
        AS ListingsWithoutAmenities
FROM listings l
LEFT JOIN listing_amenities la
    ON l.listing_id = la.listing_id;

-- 5. Verify Original and Normalized Amenity Counts

SELECT
    COUNT(*) AS MismatchedListings
FROM listings l
LEFT JOIN (
    SELECT
        listing_id,
        COUNT(*) AS AmenityCount
    FROM listing_amenities
    GROUP BY listing_id
) la
    ON l.listing_id = la.listing_id
WHERE JSON_LENGTH(l.amenities)
    <> COALESCE(la.AmenityCount, 0)
    OR l.amenities IS NULL;

-- 6. Verify Additional Listing Attributes

SELECT
    COUNT(*) AS TotalListings,
    COUNT(bathrooms_text) AS ListingsWithBathrooms,
    COUNT(description) AS ListingsWithDescription,
    COUNT(amenities) AS ListingsWithAmenityData,
    COUNT(license) AS ListingsWithLicense,
    COUNT(review_scores_cleanliness) AS ListingsWithCleanlinessRating,
    COUNT(price) AS ListingsWithPrice
FROM listings;

-- 7. Top 15 Most Common Amenities

SELECT
    a.amenity_name,
    COUNT(*) AS TotalListings,
    COUNT(l.price) AS ListingsWithPrice,
    ROUND(AVG(l.price), 2) AS AvgNightlyPrice,
    ROUND(AVG(l.review_scores_rating), 2) AS AvgReviewRating
FROM amenities a
JOIN listing_amenities la
    ON a.amenity_id = la.amenity_id
JOIN listings l
    ON la.listing_id = l.listing_id
GROUP BY
    a.amenity_id,
    a.amenity_name
ORDER BY
    TotalListings DESC
LIMIT 15;

-- 8. Average Amenities Per Listing by Borough

SELECT
    l.borough,
    COUNT(*) AS TotalListings,
    ROUND(AVG(COALESCE(la.AmenityCount, 0)), 2)
        AS AvgAmenitiesPerListing
FROM listings l
LEFT JOIN (
    SELECT
        listing_id,
        COUNT(*) AS AmenityCount
    FROM listing_amenities
    GROUP BY listing_id
) la
    ON l.listing_id = la.listing_id
GROUP BY
    l.borough
ORDER BY
    AvgAmenitiesPerListing DESC;