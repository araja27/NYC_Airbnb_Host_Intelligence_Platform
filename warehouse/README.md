# Path 1 · Host Intelligence & Warehouse Analytics

[Overview](../README.md) · [Shared source](../source/) · [Guest Concierge](../concierge/) · [Streamlit](../RUN.md)

**Host question** — How does my nightly price compare with similar properties run by other hosts?

Start with the [benchmark SQL](sql/streamlit_listing_benchmark.sql). It finds listings with the same borough, neighborhood, room type and guest capacity, then excludes the selected host. Only positive prices count toward the median. With fewer than 20 priced peers, the app reports insufficient comparables. Otherwise, prices within ±15% of the median fall within the market range. These are project rules. Changing the number of rows displayed leaves the comparison group intact.

## Follow a listing through the pipeline

1. [Extract](src/airbnb_warehouse/extract_oltp.py) reads six operational tables through Spark JDBC. It divides large reads into listing ID ranges and stages Parquet files. The project used HDFS so transformation runs could reuse the extract.
2. [Transform](src/airbnb_warehouse/pipeline.py) builds the [star schema](sql/mysql_star_schema.sql). Host, Listing, Neighborhood and Date describe the facts. Each availability row represents a listing on one calendar date. Each daily review row summarizes reviews for a listing on a date with reviews.
3. [Validate](src/airbnb_warehouse/validate.py) checks duplicate keys, missing references and stay restrictions. Three supporting tables add ratings, listing details and monthly neighborhood summaries.
4. [Publish](publish.md) loads a separate analytical MySQL schema. [Market views](sql/analytics_views.sql) and [host analytics views](sql/host_analytics_warehouse_views.sql) serve the dashboard. [Streamlit](../app.py) sends SQL through PyMySQL, then uses pandas to filter results and Altair to plot them.

## Build from MySQL

Run from this directory using Bash, Python 3.11 or 3.12, JDK 17 or 21 and MySQL Connector/J. Use a separate virtual environment for Spark. The JVM needs to trust the MySQL server certificate.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

Tests use local Spark. The optional MySQL test requires a disposable database server with `AIRBNB_TEST_MYSQL_SOCKET` set.

Set the following variables for your [operational MySQL database](../source/). Replace example values. Use a fresh staging path and output directory each run.

```bash
export MYSQL_CONNECTOR_JAR="/absolute/path/to/mysql-connector-j.jar"
export AIRBNB_OLTP_JDBC_URL='jdbc:mysql://source.example.org:3306/airbnb_nyc?sslMode=VERIFY_IDENTITY&useCursorFetch=true'
export AIRBNB_OLTP_USER='your_source_reader'
read -rsp 'Source password: ' AIRBNB_OLTP_PASSWORD
export AIRBNB_OLTP_PASSWORD
mkdir -p data
stage="$PWD/data/stage01"
bash scripts/run_from_oltp.sh "$stage" data/run01
unset AIRBNB_OLTP_PASSWORD
export STAGED_LISTINGS_PARQUET="$stage/listings"
```

For HDFS, start [the single-node service](scripts/start_local_hdfs.sh) in another terminal and set `stage=hdfs://127.0.0.1:19000/airbnb/stage01` before running the extract. Keep the service running through publication. That launcher uses temporary storage.

For the exact reference dataset, set `AIRBNB_OLTP_SNAPSHOT='Source RDS airbnb_nyc (Inside Airbnb NYC 2026-09-14)'` before extraction to enable snapshot-specific benchmark checks. Custom runs default to general validation.

Next, review `data/run01/validation_report.json` and follow the [publication steps](publish.md). Give the app a separate read-only login for the resulting views. The optional CSV pipeline builds core facts but omits the JDBC listing metadata needed for the complete app.
