-- Run in the same warehouse schema as the matching Parquet snapshot.
CREATE TABLE IF NOT EXISTS neighborhood_monthly_summary (
    neighborhood_key INT NOT NULL,
    calendar_year SMALLINT NOT NULL,
    calendar_month TINYINT NOT NULL,
    listing_nights BIGINT NOT NULL,
    active_listings BIGINT NOT NULL,
    nightly_price_sum DECIMAL(24,2),
    priced_nights BIGINT NOT NULL,
    unavailable_or_blocked_nights BIGINT NOT NULL,
    classified_nights BIGINT NOT NULL,
    estimated_revenue_upper_bound_sum DECIMAL(24,2),
    PRIMARY KEY (neighborhood_key, calendar_year, calendar_month),
    FOREIGN KEY (neighborhood_key) REFERENCES dim_neighborhood(neighborhood_key)
) ENGINE=InnoDB;

-- Use the original grouping and output columns. Divide by counted values so
-- missing prices and unknown availability stay out of the averages.
CREATE OR REPLACE VIEW vw_neighborhood_kpis_fast AS
SELECT
    n.borough,
    n.neighborhood,
    s.calendar_year,
    s.calendar_month,
    CAST(SUM(s.listing_nights) AS SIGNED) AS listing_nights,
    CAST(SUM(s.active_listings) AS SIGNED) AS active_listings,
    SUM(s.nightly_price_sum) / NULLIF(SUM(s.priced_nights), 0)
        AS average_listed_nightly_price,
    SUM(s.unavailable_or_blocked_nights) / NULLIF(SUM(s.classified_nights), 0)
        AS estimated_occupancy_proxy,
    SUM(s.estimated_revenue_upper_bound_sum) AS estimated_revenue_upper_bound
FROM neighborhood_monthly_summary s
JOIN dim_neighborhood n ON n.neighborhood_key = s.neighborhood_key
GROUP BY n.borough, n.neighborhood, s.calendar_year, s.calendar_month;
