import os
import json
from getpass import getpass
import mysql.connector

# 1. Connect to Local MySQL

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

print('Connected to local MySQL.')

try:

    # 2. Extract Listing Amenities

    cursor.execute('''
        SELECT listing_id, amenities
        FROM listings
        ORDER BY listing_id
    ''')

    listing_rows = cursor.fetchall()

    print('Listings extracted:', len(listing_rows))

    assert len(listing_rows) == 29918

    # 3. Prepare Unique Amenities

    unique_amenities = set()
    listing_amenity_names = []

    duplicate_amenities = 0
    empty_amenities = 0
    listings_without_amenities = 0

    for listing_id, amenities in listing_rows:

        amenity_list = json.loads(amenities)

        assert isinstance(amenity_list, list)

        cleaned_amenities = set()

        for amenity in amenity_list:

            assert isinstance(amenity, str)

            amenity = amenity.strip()

            if amenity == '':

                empty_amenities += 1
                continue

            assert len(amenity) <= 512

            if amenity in cleaned_amenities:

                duplicate_amenities += 1

            cleaned_amenities.add(amenity)

        if len(cleaned_amenities) == 0:

            listings_without_amenities += 1

        for amenity in sorted(cleaned_amenities):

            unique_amenities.add(amenity)

            listing_amenity_names.append(
                (int(listing_id), amenity)
            )

    print('\nAmenities Preparation:')
    print('Unique amenities:', len(unique_amenities))
    print('Listing-amenity relationships:', len(listing_amenity_names))
    print('Duplicate amenity entries:', duplicate_amenities)
    print('Empty amenity entries:', empty_amenities)
    print('Listings without amenities:', listings_without_amenities)

    assert len(unique_amenities) > 0
    assert len(listing_amenity_names) > 0

    # 4. Verify Empty Target Tables

    cursor.execute('SELECT COUNT(*) FROM amenities')

    assert cursor.fetchone()[0] == 0

    cursor.execute('SELECT COUNT(*) FROM listing_amenities')

    assert cursor.fetchone()[0] == 0

    # 5. Insert Unique Amenities

    amenity_insert = '''
        INSERT INTO amenities (
            amenity_name
        )
        VALUES (%s)
    '''

    amenity_rows = [
        (amenity,)
        for amenity in sorted(unique_amenities)
    ]

    for start in range(0, len(amenity_rows), 1000):

        cursor.executemany(
            amenity_insert,
            amenity_rows[start:start + 1000]
        )

    print('\nUnique amenities inserted:', len(amenity_rows))

    # 6. Retrieve Amenity IDs

    cursor.execute('''
        SELECT amenity_id, amenity_name
        FROM amenities
    ''')

    amenity_lookup = {
        amenity_name: int(amenity_id)
        for amenity_id, amenity_name in cursor.fetchall()
    }

    assert set(amenity_lookup) == unique_amenities

    # 7. Prepare Listing-Amenity Relationships

    relationship_rows = [
        (listing_id, amenity_lookup[amenity_name])
        for listing_id, amenity_name in listing_amenity_names
    ]

    relationship_insert = '''
        INSERT INTO listing_amenities (
            listing_id,
            amenity_id
        )
        VALUES (%s, %s)
    '''

    for start in range(0, len(relationship_rows), 5000):

        cursor.executemany(
            relationship_insert,
            relationship_rows[start:start + 5000]
        )

        if (start + 5000) % 100000 == 0:

            print(
                'Relationships processed:',
                start + 5000
            )

    # 8. Verify Database

    cursor.execute('SELECT COUNT(*) FROM amenities')
    amenity_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM listing_amenities')
    relationship_count = cursor.fetchone()[0]

    cursor.execute('''
        SELECT COUNT(DISTINCT listing_id)
        FROM listing_amenities
    ''')

    listings_with_amenities = cursor.fetchone()[0]

    print('\nMySQL Verification:')
    print('Total unique amenities:', amenity_count)
    print('Total listing-amenity relationships:', relationship_count)
    print('Listings with amenities:', listings_with_amenities)
    print('Listings without amenities:', listings_without_amenities)

    assert amenity_count == len(unique_amenities)
    assert relationship_count == len(relationship_rows)

    assert (
        listings_with_amenities +
        listings_without_amenities == 29918
    )

    connection.commit()

    print('\nData validation passed.')
    print('Real Airbnb amenities loaded successfully!')

except Exception:

    connection.rollback()
    raise

finally:

    cursor.close()
    connection.close()