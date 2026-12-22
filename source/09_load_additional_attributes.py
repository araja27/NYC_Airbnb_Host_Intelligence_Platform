import os
from getpass import getpass
import pandas as pd
import mysql.connector

# 1. Read Original Listings

file_path = os.path.join(
    os.path.dirname(__file__),
    'data',
    'listings.csv.gz'
)

data = pd.read_csv(
    file_path,
    low_memory=False,
    dtype={
        'id': 'int64',
        'host_id': 'int64'
    }
)

print('Original listing rows:', len(data))

# 2. Prepare Additional Host Attributes

host_conflicts = (
    data.groupby('host_id')['host_listings_count']
    .nunique()
    .gt(1)
    .sum()
)

print('Conflicting host listing counts:', host_conflicts)

assert host_conflicts == 0

hosts = data[[
    'host_id',
    'host_listings_count'
]].drop_duplicates(subset=['host_id'])

print('Hosts prepared:', len(hosts))

# 3. Prepare Additional Listing Attributes

listings = data[[
    'id',
    'bathrooms_text',
    'description',
    'amenities',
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
]].copy()

listings = listings.rename(columns={
    'id': 'listing_id'
})

listings['first_review'] = pd.to_datetime(
    listings['first_review'],
    format='%Y-%m-%d'
).dt.date

listings['last_review'] = pd.to_datetime(
    listings['last_review'],
    format='%Y-%m-%d'
).dt.date

print('Listings prepared:', len(listings))

assert len(hosts) == 16148
assert len(listings) == 29918
assert hosts['host_id'].is_unique
assert listings['listing_id'].is_unique

# 4. Convert Missing Values for MySQL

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

# 5. Connect to Local MySQL

password = os.environ.get('MYSQL_PASSWORD') or getpass(
    'Enter your local MySQL password: '
)

connection = mysql.connector.connect(
    host='localhost',
    user=os.environ['AIRBNB_OLTP_USER'],
    password=password,
    port=3306,
    database='airbnb_nyc',
    charset='utf8mb4'
)

cursor = connection.cursor()

print('\nConnected to local MySQL.')

try:

    cursor.execute('SELECT host_id FROM hosts')
    database_host_ids = {row[0] for row in cursor.fetchall()}

    cursor.execute('SELECT listing_id FROM listings')
    database_listing_ids = {row[0] for row in cursor.fetchall()}

    assert database_host_ids == set(hosts['host_id'])
    assert database_listing_ids == set(listings['listing_id'])

    # 6. Update Hosts

    host_update = '''
        UPDATE hosts
        SET host_listings_count = %s
        WHERE host_id = %s
    '''

    host_rows = convert_rows(hosts[[
        'host_listings_count',
        'host_id'
    ]])

    for start in range(0, len(host_rows), 1000):

        cursor.executemany(
            host_update,
            host_rows[start:start + 1000]
        )

    print('Hosts processed:', len(host_rows))

    # 7. Update Listings

    listing_update = '''
        UPDATE listings
        SET bathrooms_text = %s,
            description = %s,
            amenities = %s,
            license = %s,
            review_scores_accuracy = %s,
            review_scores_cleanliness = %s,
            review_scores_checkin = %s,
            review_scores_communication = %s,
            review_scores_location = %s,
            review_scores_value = %s,
            first_review = %s,
            last_review = %s,
            listing_url = %s,
            picture_url = %s
        WHERE listing_id = %s
    '''

    listing_rows = convert_rows(listings[[
        'bathrooms_text',
        'description',
        'amenities',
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
        'picture_url',
        'listing_id'
    ]])

    for start in range(0, len(listing_rows), 1000):

        cursor.executemany(
            listing_update,
            listing_rows[start:start + 1000]
        )

        print(
            'Listings processed:',
            min(start + 1000, len(listing_rows))
        )

    # 8. Verify Enhanced Database

    cursor.execute('SELECT COUNT(*) FROM hosts')
    host_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM listings')
    listing_count = cursor.fetchone()[0]

    print('\nMySQL Verification:')
    print('Total hosts:', host_count)
    print('Total listings:', listing_count)

    assert host_count == 16148
    assert listing_count == 29918

    cursor.execute('SELECT COUNT(host_listings_count) FROM hosts')
    populated_hosts = cursor.fetchone()[0]

    print('Hosts with listing counts:', populated_hosts)

    assert populated_hosts == hosts['host_listings_count'].count()

    print('\nAdditional Listing Attributes:')

    for column in listings.columns:

        if column != 'listing_id':

            cursor.execute(
                'SELECT COUNT(' + column + ') FROM listings'
            )

            populated_count = cursor.fetchone()[0]

            print(column + ':', populated_count)

            assert populated_count == listings[column].count()

    connection.commit()

    print('\nData validation passed.')
    print('Additional Airbnb attributes loaded successfully!')

except Exception:

    connection.rollback()
    raise

finally:

    cursor.close()
    connection.close()