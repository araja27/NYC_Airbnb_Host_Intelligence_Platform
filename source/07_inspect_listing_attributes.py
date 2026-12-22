import os
import pandas as pd

# 1. Read Original Listings

file_path = os.path.join(
    os.path.dirname(__file__),
    'data',
    'listings.csv.gz'
)

data = pd.read_csv(file_path, low_memory=False)

print('Total listings:', len(data))
print('Total columns:', len(data.columns))

# 2. Select Additional Attributes

additional_columns = [
    'host_since',
    'host_response_time',
    'host_response_rate',
    'host_acceptance_rate',
    'host_listings_count',
    'host_total_listings_count',
    'description',
    'neighborhood_overview',
    'bathrooms',
    'bathrooms_text',
    'amenities',
    'instant_bookable',
    'license',
    'review_scores_accuracy',
    'review_scores_cleanliness',
    'review_scores_checkin',
    'review_scores_communication',
    'review_scores_location',
    'review_scores_value',
    'first_review',
    'last_review',
    'listing_url',
    'picture_url'
]

# 3. Inspect Data Quality

print('\nAdditional Attribute Summary:')

for column in additional_columns:

    if column in data.columns:

        print('\nColumn:', column)
        print('Data type:', data[column].dtype)
        print('Missing values:', data[column].isna().sum())
        print('Unique values:', data[column].nunique())
        print('Sample values:')
        print(data[column].dropna().head(3).to_string(index=False))

    else:

        print('\nColumn not found:', column)

# 4. Inspect Amenities

if 'amenities' in data.columns:

    print('\nSample Amenities:')
    print(data['amenities'].dropna().iloc[0])