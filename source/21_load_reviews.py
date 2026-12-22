import os
from pathlib import Path
from getpass import getpass
import pandas as pd
import mysql.connector

file_path = Path(__file__).resolve().parent / 'exports' / 'reviews_clean.csv'

connection = mysql.connector.connect(
    host='localhost',
    user=os.environ['AIRBNB_OLTP_USER'],
    password=getpass('MySQL password: '),
    database='airbnb_nyc',
    charset='utf8mb4'
)

cursor = connection.cursor()

query = """
INSERT INTO reviews
    (listing_id, review_id, date, reviewer_id, reviewer_name, comments)
VALUES (%s, %s, %s, %s, %s, %s)
"""

cursor.execute("SELECT COUNT(*) FROM reviews")

if cursor.fetchone()[0] != 0:
    cursor.close()
    connection.close()
    raise ValueError('Reviews table is not empty.')

total_rows = 0

try:
    for chunk in pd.read_csv(
        file_path,
        chunksize=5000,
        dtype={
            'listing_id': 'int64',
            'review_id': 'int64',
            'reviewer_id': 'Int64'
        },
        keep_default_na=False,
        na_values=['']
    ):

        chunk = chunk.astype(object).where(pd.notna(chunk), None)

        rows = list(chunk.itertuples(index=False, name=None))

        cursor.executemany(query, rows)
        connection.commit()

        total_rows += len(rows)

        if total_rows % 50000 == 0:
            print(f'Loaded {total_rows:,} review records')

    print(f'Total review records loaded: {total_rows:,}')

except Exception:
    connection.rollback()
    raise

finally:
    cursor.close()
    connection.close()