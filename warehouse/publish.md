# Publish a validated warehouse

Use a fresh schema name for each run. Replace the example paths and snapshot label below with yours.

## 1. Prepare the writer connection

Run from the project root on a machine that can reach private RDS. Use the
warehouse owner or an approved writer that can create the schema, load the
tables, and create the views. Use the RDS CA bundle for the MySQL client and
the trusted Java CA setup for Connector/J. Set `AIRBNB_RDS_HOST`,
`AIRBNB_RDS_CA`, `AIRBNB_DW_USER`, and `MYSQL_CONNECTOR_JAR`. Use your
secret handling for `AIRBNB_DW_PASSWORD`.

Check that TLS connects successfully and that RDS has enough free storage
for a second copy of the tables and indexes. The input directory must have
its passing `validation_report.json`, `pipeline_metrics.json`, and the six
Parquet tables. The extraction report beside it records the original JDBC
source and HDFS counts.

## 2. Create and load the new schema

Generate the DDL separately, then apply it with a TLS-verified client. The
first statement creates a new database and will fail if that name exists.
The MySQL client prompts for the password when `-p` is present.

```bash
schema=airbnb_dw_run01
input=data/run01

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" tables > "$input/publication-tables.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-tables.sql"
```

Prepare the dashboard tables for this exact run. Build the detailed ratings,
listing metadata, and fast neighborhood summary if they're absent. The two
listing builders compare every key with `dim_listing`. Pass the matching HDFS
listings URI or its archived Parquet copy.

```bash
PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.host_ratings \
  --listings "$STAGED_LISTINGS_PARQUET" --warehouse "$input"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.listing_metadata \
  --listings "$STAGED_LISTINGS_PARQUET" --warehouse "$input"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.neighborhood_summary \
  --warehouse "$input"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" host-analytics-tables > "$input/publication-host-analytics-tables.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-host-analytics-tables.sql"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" listing-detail-tables > "$input/publication-detail-tables.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-detail-tables.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p "$schema" \
  < sql/neighborhood_kpis_fast.sql
```

For the December 3 publication, the MySQL loader streamed all nine Parquet
tables in memory over TLS. The RDS instance already supported `LOCAL INFILE`.
The loader requires an empty versioned schema and stops if MySQL reports a
warning or a short batch. Keep the console output with the run.

```bash
PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.load_mysql_bulk \
  --warehouse "$input" --schema "$schema"
```

The Spark JDBC writer offers another way to load the same nine tables. The
URL assumes the Spark JVM already trusts the RDS CA.

```bash
export AIRBNB_DW_JDBC_URL="jdbc:mysql://$AIRBNB_RDS_HOST:3306/$schema?sslMode=VERIFY_IDENTITY&rewriteBatchedStatements=true&connectTimeout=10000&socketTimeout=180000"
AIRBNB_WAREHOUSE_DIR="$input" AIRBNB_SPARK_MASTER='local[2]' \
  ./scripts/load_mysql.sh --num-partitions 128 --batch-size 1000 --include-dashboard-tables
```

If the load stops, confirm the original writer has exited before using the
Spark JDBC writer's `--resume` option with the same schema and Parquet
snapshot. Resume fills missing keys for that run.

On December 3, the TLS connection dropped during the calendar load. The
publisher checked the saved hashes of all 84 inputs and resumed the same
bulk job after 7,496,082 committed calendar rows. It skipped committed
batches and verified the completed tables before granting read access.

## 3. Install views and verify before app cutover

```bash
PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" views > "$input/publication-views.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-views.sql"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" host-analytics-views > "$input/publication-host-analytics-views.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-host-analytics-views.sql"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.schema_sql \
  --schema "$schema" listing-detail-views > "$input/publication-detail-views.sql"

mysql --host "$AIRBNB_RDS_HOST" --user "$AIRBNB_DW_USER" \
  --ssl-mode=VERIFY_IDENTITY --ssl-ca="$AIRBNB_RDS_CA" -p \
  < "$input/publication-detail-views.sql"

PYTHONPATH=src .venv/bin/python -m airbnb_warehouse.verify_publication \
  --schema "$schema" --warehouse "$input" \
  --output "$input/rds_validation_report.json"
```

Save the load log and the verification report. Together they identify the
RDS-sourced run and its serving schema. For the original snapshot, expect 10,920,077 availability facts,
961,594 listing-day review facts, 999,099 reviews, and 143 flagged stay
restrictions. The verifier checks the dashboard columns, the fast neighborhood
total, and the two listing benchmarks for the reference snapshot. It also checks the three
host analytics views and the listing catalog and details counts.

