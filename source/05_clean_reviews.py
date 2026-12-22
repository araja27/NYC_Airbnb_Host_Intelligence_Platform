import os
import pandas as pd

# 1. Read Original Reviews

file_path = os.path.join(
    os.path.dirname(__file__),
    'data',
    'reviews.csv.gz'
)

output_folder = os.path.join(
    os.path.dirname(__file__),
    'exports'
)

reviews = pd.read_csv(
    file_path,
    dtype={
        'listing_id': 'Int64',
        'id': 'Int64',
        'reviewer_id': 'Int64',
        'reviewer_name': 'string',
        'comments': 'string'
    },
    keep_default_na=False
)

print('Original review rows:', len(reviews))

# 2. Prepare Reviews

reviews = reviews.rename(columns={
    'id': 'review_id'
})

reviews['date'] = pd.to_datetime(
    reviews['date'],
    format='%Y-%m-%d',
    errors='coerce'
)

reviews['comments'] = reviews['comments'].replace(
    ['N/A', 'NA', 'n/a', 'None'],
    pd.NA
)

# 3. Read Cleaned Listings

listings = pd.read_csv(
    os.path.join(output_folder, 'listings_clean.csv'),
    usecols=['listing_id']
)

# 4. Data Quality Verification

duplicate_reviews = reviews.duplicated(
    subset=['review_id']
).sum()

missing_review_ids = reviews['review_id'].isna().sum()

missing_listing_ids = reviews['listing_id'].isna().sum()

invalid_listings = (
    ~reviews['listing_id'].isin(listings['listing_id'])
).sum()

invalid_dates = reviews['date'].isna().sum()

missing_comments = (
    reviews['comments'].fillna('').str.strip() == ''
).sum()

print('\nData Quality Verification:')
print('Duplicate review IDs:', duplicate_reviews)
print('Missing review IDs:', missing_review_ids)
print('Missing listing IDs:', missing_listing_ids)
print('Invalid listing IDs:', invalid_listings)
print('Invalid review dates:', invalid_dates)
print('Missing or empty comments:', missing_comments)
print('Reviews with nonmissing text:', len(reviews) - missing_comments)
print('Unique reviewed listings:', reviews['listing_id'].nunique())
print('Earliest review date:', reviews['date'].min())
print('Latest review date:', reviews['date'].max())

assert len(reviews) == 999099
assert duplicate_reviews == 0
assert missing_review_ids == 0
assert missing_listing_ids == 0
assert invalid_listings == 0
assert invalid_dates == 0
assert missing_comments == 276

print('\nData validation passed.')

# 5. Export Cleaned Reviews

reviews.to_csv(
    os.path.join(output_folder, 'reviews_clean.csv'),
    index=False,
    date_format='%Y-%m-%d'
)

print('\nExport Summary:')
print('reviews_clean.csv:', len(reviews), 'rows')

print('\nReal Airbnb reviews exported successfully!')