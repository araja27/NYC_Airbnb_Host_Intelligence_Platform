# Shared source · Inside Airbnb to MySQL

[Overview](../README.md) · [Warehouse](../warehouse/) · [Concierge](../concierge/)

Both pipelines start with the same six tables in MySQL 8. The loaders here prepare a **fresh local** database called `airbnb_nyc`. If you already have a compatible database, start with either pipeline.

Use Bash in this directory, Python 3.11 or 3.12, and a local MySQL account authorized to create and populate this schema. Use an isolated instance. The scripts create objects, change tables and insert data. They are not a repeatable migration.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export AIRBNB_OLTP_USER='your_local_loader'
bash download.sh
```

The [download script](download.sh) points to the September 14, 2026 NYC archive. Availability may change. You can also place the detailed files `listings.csv.gz`, `reviews.csv.gz` and `calendar.csv.gz` under `source/data/`. The GeoJSON file is optional. Several scripts assert exact snapshot counts. Investigate discrepancies before adapting those checks to another release.

## Database model

![The six MySQL tables and their relationships](docs/schema.png)

[Column definitions](docs/data_dictionary.csv) · [Generate field metadata](24_generate_data_dictionary.sql)

## Build order

Run each block separately and stop if a step fails. The numbers reflect development order. **Export step 04 needs the columns added in 08 and 09.**

```bash
mysql -u "$AIRBNB_OLTP_USER" -p < 01_create_database.sql
python 02_load_listings.py
mysql -u "$AIRBNB_OLTP_USER" -p < 03_verify_database.sql
python 07_inspect_listing_attributes.py
mysql -u "$AIRBNB_OLTP_USER" -p < 08_enhance_database.sql
python 09_load_additional_attributes.py
mysql -u "$AIRBNB_OLTP_USER" -p < 10_create_amenities.sql
python 11_load_amenities.py
mysql -u "$AIRBNB_OLTP_USER" -p < 12_verify_enhanced_database.sql
```

The listings file supplies host attributes. Each host appears once in `hosts`. The amenities loader parses the JSON array, assigns each distinct amenity an ID and links it to listings through `listing_amenities`.

```bash
python 04_export_real_data.py
python 05_clean_reviews.py
python 06_clean_calendar.py
mysql -u "$AIRBNB_OLTP_USER" -p < 19_create_calendar_reviews.sql
python 20_load_calendar.py
python 21_load_reviews.py
mysql -u "$AIRBNB_OLTP_USER" -p < 22_verify_complete_database.sql
```

[07](07_inspect_listing_attributes.py) inspects source fields. Scripts 13–18 are optional operational analytics. The app uses the [warehouse versions](../warehouse/sql/). For the downstream database paths, provide the completed schema on a reachable MySQL server with a trusted TLS certificate. Copying a local database to RDS is a separate administrative step.

For the original database checks, run [18](18_create_analytics_views.sql) before [host_analytics.py](host_analytics.py). The Python script uses the source account and prompts for a password if MYSQL_PASSWORD is unset.

[23](23_create_readonly_users.sql) is an optional administrator template for two read-only accounts. It defaults to localhost. For remote access, choose the authorized client hosts and grant only the access required. Store generated passwords privately.
