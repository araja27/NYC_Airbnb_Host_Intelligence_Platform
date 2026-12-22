USE airbnb_nyc;

CREATE TABLE IF NOT EXISTS calendar (
    listing_id BIGINT NOT NULL,
    date DATE NOT NULL,
    available CHAR(1) NOT NULL,
    minimum_nights BIGINT,
    maximum_nights BIGINT,

    PRIMARY KEY (listing_id, date),
    FOREIGN KEY (listing_id) REFERENCES listings(listing_id),
    INDEX idx_calendar_date (date),
    CHECK (available IN ('t', 'f'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reviews (
    listing_id BIGINT NOT NULL,
    review_id BIGINT NOT NULL,
    date DATE NOT NULL,
    reviewer_id BIGINT,
    reviewer_name TEXT,
    comments LONGTEXT,

    PRIMARY KEY (review_id),
    FOREIGN KEY (listing_id) REFERENCES listings(listing_id),
    INDEX idx_reviews_listing_id (listing_id),
    INDEX idx_reviews_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

SHOW TABLES;

DESCRIBE calendar;

DESCRIBE reviews;