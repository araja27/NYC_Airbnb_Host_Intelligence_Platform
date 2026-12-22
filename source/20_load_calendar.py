import os
from pathlib import Path
from getpass import getpass
import pandas as pd
import mysql.connector

file_path = Path(__file__).resolve().parent / 'exports' / 'calendar_clean.csv'

connection = mysql.connector.connect(
    host='localhost',
    user=os.environ['AIRBNB_OLTP_USER'],
    password=getpass('MySQL password: '),
    database='airbnb_nyc',
    charset='utf8mb4'
)

cursor = connection.cursor()

query = """
INSERT INTO calendar
    (listing_id, date, available, minimum_nights, maximum_nights)
VALUES (%s, %s, %s, %s, %s)
"""

cursor.execute("SELECT COUNT(*) FROM calendar")

if cursor.fetchone()[0] != 0:
    cursor.close()
    connection.close()
    raise ValueError('Calendar table is not empty.')

total_rows = 0

try:
    for chunk in pd.read_csv(file_path, chunksize=20000):

        rows = list(chunk.itertuples(index=False, name=None))

        cursor.executemany(query, rows)
        connection.commit()

        total_rows += len(rows)

        if total_rows % 200000 == 0:
            print(f'Loaded {total_rows:,} calendar records')

    print(f'Total calendar records loaded: {total_rows:,}')

except Exception:
    connection.rollback()
    raise

finally:
    cursor.close()
    connection.close()