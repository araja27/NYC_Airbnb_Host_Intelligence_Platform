import os
import pandas as pd

# 1. Set File Paths

file_path = os.path.join(
    os.path.dirname(__file__),
    'data',
    'calendar.csv.gz'
)

output_folder = os.path.join(
    os.path.dirname(__file__),
    'exports'
)

output_file = os.path.join(
    output_folder,
    'calendar_clean.csv'
)

temp_file = output_file + '.tmp'

# 2. Read Cleaned Listings

listings = pd.read_csv(
    os.path.join(output_folder, 'listings_clean.csv'),
    usecols=['listing_id']
)

# 3. Initialize Validation Variables

total_rows = 0
missing_listing_ids = 0
invalid_listings = 0
invalid_dates = 0
invalid_availability = 0
available_days = 0
unavailable_days = 0
missing_minimum_nights = 0
missing_maximum_nights = 0

unique_listings = set()

earliest_date = None
latest_date = None

# 4. Process Calendar Data in Chunks

for chunk in pd.read_csv(
    file_path,
    chunksize=500000,
    dtype={
        'listing_id': 'Int64',
        'available': 'string',
        'minimum_nights': 'Int64',
        'maximum_nights': 'Int64'
    }
):

    chunk['date'] = pd.to_datetime(
        chunk['date'],
        format='%Y-%m-%d',
        errors='coerce'
    )

    missing_listing_ids += chunk['listing_id'].isna().sum()

    invalid_listings += (
        ~chunk['listing_id'].isin(listings['listing_id'])
    ).sum()

    invalid_dates += chunk['date'].isna().sum()

    invalid_availability += (
        ~chunk['available'].isin(['t', 'f'])
    ).sum()

    available_days += (
        chunk['available'] == 't'
    ).sum()

    unavailable_days += (
        chunk['available'] == 'f'
    ).sum()

    missing_minimum_nights += (
        chunk['minimum_nights'].isna().sum()
    )

    missing_maximum_nights += (
        chunk['maximum_nights'].isna().sum()
    )

    unique_listings.update(
        chunk['listing_id'].dropna().unique()
    )

    chunk_min_date = chunk['date'].min()
    chunk_max_date = chunk['date'].max()

    if earliest_date is None:
        earliest_date = chunk_min_date

    else:
        earliest_date = min(earliest_date, chunk_min_date)

    if latest_date is None:
        latest_date = chunk_max_date

    else:
        latest_date = max(latest_date, chunk_max_date)

    assert chunk['listing_id'].notna().all()
    assert chunk['listing_id'].isin(listings['listing_id']).all()
    assert chunk['date'].notna().all()
    assert chunk['available'].isin(['t', 'f']).all()

    chunk.to_csv(
        temp_file,
        mode='w' if total_rows == 0 else 'a',
        header=(total_rows == 0),
        index=False,
        date_format='%Y-%m-%d'
    )

    total_rows += len(chunk)

    print('Calendar rows processed:', total_rows)

# 5. Data Quality Verification

print('\nData Quality Verification:')
print('Total calendar rows:', total_rows)
print('Unique listings:', len(unique_listings))
print('Missing listing IDs:', missing_listing_ids)
print('Invalid listing IDs:', invalid_listings)
print('Invalid dates:', invalid_dates)
print('Invalid availability values:', invalid_availability)
print('Available listing-days:', available_days)
print('Unavailable listing-days:', unavailable_days)
print('Missing minimum nights:', missing_minimum_nights)
print('Missing maximum nights:', missing_maximum_nights)
print('Earliest calendar date:', earliest_date)
print('Latest calendar date:', latest_date)

assert total_rows == 10920077
assert len(unique_listings) == 29918
assert missing_listing_ids == 0
assert invalid_listings == 0
assert invalid_dates == 0
assert invalid_availability == 0
assert available_days + unavailable_days == total_rows

print('\nData validation passed.')

# 6. Export Cleaned Calendar

os.replace(temp_file, output_file)

print('\nExport Summary:')
print('calendar_clean.csv:', total_rows, 'rows')

print('\nReal Airbnb calendar data exported successfully!')