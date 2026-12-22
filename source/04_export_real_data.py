import os
from getpass import getpass
import pandas as pd
import mysql.connector

# 1. Set Output Folder

output_folder = os.path.join(
    os.path.dirname(__file__),
    'exports'
)

os.makedirs(output_folder, exist_ok=True)

# 2. Connect to Local MySQL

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

print('Connected to local MySQL.')

# 3. Query MySQL to DataFrame

def query_to_dataframe(connection, query):

    cursor = connection.cursor()
    cursor.execute(query)

    rows = cursor.fetchall()
    columns = [column[0] for column in cursor.description]

    cursor.close()

    return pd.DataFrame(rows, columns=columns)

# 4. Extract Hosts

host_query = '''
    SELECT
        host_id,
        host_name,
        host_location,
        host_is_superhost,
        host_identity_verified,
        host_listings_count
    FROM hosts
    ORDER BY host_id
'''

hosts = query_to_dataframe(
    connection,
    host_query
)

print('Hosts extracted:', len(hosts))

# 5. Extract Listings

listing_query = '''
    SELECT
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
        estimated_revenue_l365d,
        bathrooms_text,
        description,
        amenities,
        license,
        review_scores_accuracy,
        review_scores_cleanliness,
        review_scores_checkin,
        review_scores_communication,
        review_scores_location,
        review_scores_value,
        first_review,
        last_review,
        listing_url,
        picture_url
    FROM listings
    ORDER BY listing_id
'''

listings = query_to_dataframe(
    connection,
    listing_query
)

print('Listings extracted:', len(listings))

# 6. Validate Data

duplicate_hosts = hosts.duplicated(
    subset=['host_id']
).sum()

duplicate_listings = listings.duplicated(
    subset=['listing_id']
).sum()

invalid_hosts = (
    ~listings['host_id'].isin(hosts['host_id'])
).sum()

missing_prices = listings['price'].isna().sum()

print('\nData Quality Verification:')
print('Duplicate host IDs:', duplicate_hosts)
print('Duplicate listing IDs:', duplicate_listings)
print('Listings without valid hosts:', invalid_hosts)
print('Missing listing prices:', missing_prices)

assert len(hosts) == 16148
assert len(listings) == 29918
assert len(hosts.columns) == 6
assert len(listings.columns) == 34
assert duplicate_hosts == 0
assert duplicate_listings == 0
assert invalid_hosts == 0
assert missing_prices == 10512

assert hosts['host_listings_count'].count() == 16148
assert listings['bathrooms_text'].count() == 29811
assert listings['description'].count() == 29772
assert listings['amenities'].count() == 29918
assert listings['license'].count() == 5127
assert listings['review_scores_accuracy'].count() == 21798
assert listings['review_scores_cleanliness'].count() == 21804
assert listings['review_scores_checkin'].count() == 21796
assert listings['review_scores_communication'].count() == 21801
assert listings['review_scores_location'].count() == 21795
assert listings['review_scores_value'].count() == 21795
assert listings['first_review'].count() == 21804
assert listings['last_review'].count() == 21804
assert listings['listing_url'].count() == 29918
assert listings['picture_url'].count() == 29918

print('Data validation passed.')

# 7. Export Hosts and Listings

hosts.to_csv(
    os.path.join(output_folder, 'hosts_clean.csv'),
    index=False
)

listings.to_csv(
    os.path.join(output_folder, 'listings_clean.csv'),
    index=False
)

print('\nEnhanced hosts and listings exported.')

# 8. Prepare Listing Lookup for Team Integration

listing_lookup = listings[[
    'listing_id',
    'host_id',
    'listing_name',
    'borough',
    'neighbourhood',
    'room_type',
    'price',
    'review_scores_rating'
]].copy()

listing_lookup.to_csv(
    os.path.join(output_folder, 'listing_lookup.csv'),
    index=False
)

print('Listing lookup exported:', len(listing_lookup))

# 9. Final Verification

print('\nExport Summary:')

print(
    'hosts_clean.csv:',
    len(hosts), 'rows,',
    len(hosts.columns), 'columns'
)

print(
    'listings_clean.csv:',
    len(listings), 'rows,',
    len(listings.columns), 'columns'
)

print(
    'listing_lookup.csv:',
    len(listing_lookup), 'rows,',
    len(listing_lookup.columns), 'columns'
)

connection.close()

print('\nReal Airbnb data exported successfully!')