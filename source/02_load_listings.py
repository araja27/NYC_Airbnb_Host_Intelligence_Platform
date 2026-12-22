import os
from getpass import getpass
import pandas as pd
import mysql.connector

file_path = os.path.join(
    os.path.dirname(__file__),
    'data',
    'listings.csv.gz'
)

data = pd.read_csv(file_path, low_memory=False)

print('Total listing rows:', len(data))
print('Unique listings:', data['id'].nunique())
print('Unique hosts:', data['host_id'].nunique())

assert data['id'].notna().all()
assert data['host_id'].notna().all()
assert data['id'].is_unique

# 1. Prepare Hosts

hosts = data[[
    'host_id',
    'host_name',
    'host_location',
    'host_is_superhost',
    'host_identity_verified'
]].drop_duplicates(subset=['host_id'])

# 2. Prepare Listings

listings = data[[
    'id',
    'host_id',
    'name',
    'neighbourhood_cleansed',
    'neighbourhood_group_cleansed',
    'property_type',
    'room_type',
    'latitude',
    'longitude',
    'accommodates',
    'bedrooms',
    'beds',
    'price',
    'minimum_nights',
    'maximum_nights',
    'number_of_reviews',
    'review_scores_rating',
    'availability_365',
    'estimated_occupancy_l365d',
    'estimated_revenue_l365d'
]].copy()

listings = listings.rename(columns={
    'id': 'listing_id',
    'name': 'listing_name',
    'neighbourhood_cleansed': 'neighbourhood',
    'neighbourhood_group_cleansed': 'borough'
})

listings['price'] = pd.to_numeric(
    listings['price']
    .str.replace('$', '', regex=False)
    .str.replace(',', '', regex=False),
    errors='coerce'
)

assert len(hosts) == 16148
assert len(listings) == 29918
assert listings['host_id'].isin(hosts['host_id']).all()

print('Hosts prepared:', len(hosts))
print('Listings prepared:', len(listings))
print('Missing listing prices:', listings['price'].isna().sum())

# 3. Convert Missing Values for MySQL

def convert_rows(df):

    rows = []

    for row in df.itertuples(index=False, name=None):

        clean_row = []

        for value in row:

            if pd.isna(value):
                clean_row.append(None)

            elif hasattr(value, 'item'):
                clean_row.append(value.item())

            else:
                clean_row.append(value)

        rows.append(tuple(clean_row))

    return rows

# 4. Connect to Local MySQL

password = os.environ.get('MYSQL_PASSWORD') or getpass(
    'Enter your local MySQL password: '
)

connection = mysql.connector.connect(
    host='localhost',
    user=os.environ['AIRBNB_OLTP_USER'],
    password=password,
    port=3306,
    database='airbnb_nyc'
)

cursor = connection.cursor()

print('Connected to local MySQL.')

# 5. Insert Hosts

host_insert = '''
    INSERT IGNORE INTO hosts (
        host_id,
        host_name,
        host_location,
        host_is_superhost,
        host_identity_verified
    )
    VALUES (%s, %s, %s, %s, %s)
'''

host_rows = convert_rows(hosts)

for start in range(0, len(host_rows), 1000):

    cursor.executemany(
        host_insert,
        host_rows[start:start + 1000]
    )

connection.commit()

print('Hosts processed:', len(host_rows))

# 6. Insert Listings

listing_insert = '''
    INSERT IGNORE INTO listings (
        listing_id,
        host_id,
        listing_name,
        neighbourhood,
        borough,
        property_type,
        room_type,
        latitude,
        longitude,
        accommodates,
        bedrooms,
        beds,
        price,
        minimum_nights,
        maximum_nights,
        number_of_reviews,
        review_scores_rating,
        availability_365,
        estimated_occupancy_l365d,
        estimated_revenue_l365d
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s
    )
'''

listing_rows = convert_rows(listings)

for start in range(0, len(listing_rows), 1000):

    cursor.executemany(
        listing_insert,
        listing_rows[start:start + 1000]
    )

connection.commit()

print('Listings processed:', len(listing_rows))

# 7. Verification

cursor.execute('SELECT COUNT(*) FROM hosts')
host_count = cursor.fetchone()[0]

cursor.execute('SELECT COUNT(*) FROM listings')
listing_count = cursor.fetchone()[0]

cursor.execute('''
    SELECT COUNT(*)
    FROM listings l
    LEFT JOIN hosts h
        ON l.host_id = h.host_id
    WHERE h.host_id IS NULL
''')

orphan_count = cursor.fetchone()[0]

print('\nMySQL Verification:')
print('Hosts:', host_count)
print('Listings:', listing_count)
print('Listings without a valid host:', orphan_count)

assert host_count == 16148
assert listing_count == 29918
assert orphan_count == 0

cursor.close()
connection.close()

print('\nAirbnb data loaded successfully!')