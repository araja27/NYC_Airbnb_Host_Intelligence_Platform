USE airbnb_nyc;

-- 1. Overall Amenity Price Comparison

SELECT
    amenity_name,
    ListingsWithAmenity,
    ListingsWithoutAmenity,
    ROUND(AvgPriceWith, 2) AS AvgPriceWith,
    ROUND(AvgPriceWithout, 2) AS AvgPriceWithout,
    ROUND(AvgPriceWith - AvgPriceWithout, 2)
        AS PriceDifference,
    ROUND((AvgPriceWith - AvgPriceWithout) * 100.0 /
        NULLIF(AvgPriceWithout, 0), 2)
        AS PriceDifferencePercentage
FROM (
    SELECT
        a.amenity_name,
        COUNT(CASE WHEN la.amenity_id IS NOT NULL
            THEN 1 END) AS ListingsWithAmenity,
        COUNT(CASE WHEN la.amenity_id IS NULL
            THEN 1 END) AS ListingsWithoutAmenity,
        AVG(CASE WHEN la.amenity_id IS NOT NULL
            THEN l.price END) AS AvgPriceWith,
        AVG(CASE WHEN la.amenity_id IS NULL
            THEN l.price END) AS AvgPriceWithout
    FROM amenities a
    CROSS JOIN listings l
    LEFT JOIN listing_amenities la
        ON a.amenity_id = la.amenity_id
        AND l.listing_id = la.listing_id
    WHERE a.amenity_name IN (
        'Wifi',
        'Kitchen',
        'Air conditioning',
        'Heating',
        'Washer',
        'Dryer',
        'Dedicated workspace',
        'Free parking on premises'
    )
        AND l.price > 0
        AND JSON_LENGTH(l.amenities) > 0
    GROUP BY a.amenity_name
) t
ORDER BY PriceDifferencePercentage DESC;

-- 2. Amenity Price Comparison Within Similar Properties

WITH amenity_segments AS (
    SELECT
        a.amenity_name,
        l.borough,
        l.room_type,
        l.accommodates,
        COUNT(CASE WHEN la.amenity_id IS NOT NULL
            THEN 1 END) AS ListingsWithAmenity,
        COUNT(CASE WHEN la.amenity_id IS NULL
            THEN 1 END) AS ListingsWithoutAmenity,
        AVG(CASE WHEN la.amenity_id IS NOT NULL
            THEN l.price END) AS AvgPriceWith,
        AVG(CASE WHEN la.amenity_id IS NULL
            THEN l.price END) AS AvgPriceWithout
    FROM amenities a
    CROSS JOIN listings l
    LEFT JOIN listing_amenities la
        ON a.amenity_id = la.amenity_id
        AND l.listing_id = la.listing_id
    WHERE a.amenity_name IN (
        'Wifi',
        'Kitchen',
        'Air conditioning',
        'Heating',
        'Washer',
        'Dryer',
        'Dedicated workspace',
        'Free parking on premises'
    )
        AND l.price > 0
        AND JSON_LENGTH(l.amenities) > 0
        AND l.borough IS NOT NULL
        AND l.room_type IS NOT NULL
        AND l.accommodates > 0
    GROUP BY
        a.amenity_name,
        l.borough,
        l.room_type,
        l.accommodates
    HAVING ListingsWithAmenity >= 20
        AND ListingsWithoutAmenity >= 20
)

SELECT
    amenity_name,
    COUNT(*) AS ComparableSegments,
    SUM(ListingsWithAmenity) AS ListingsWithAmenity,
    SUM(ListingsWithoutAmenity) AS ListingsWithoutAmenity,
    ROUND(
        SUM(
            (AvgPriceWith - AvgPriceWithout) *
            LEAST(ListingsWithAmenity, ListingsWithoutAmenity)
        ) /
        NULLIF(
            SUM(LEAST(ListingsWithAmenity, ListingsWithoutAmenity)),
            0
        ), 2
    ) AS AdjustedPriceDifference
FROM amenity_segments
GROUP BY amenity_name
ORDER BY AdjustedPriceDifference DESC;