#!/usr/bin/env bash
# Build and validate the warehouse from the source five cleaned CSVs.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

export PYTHONPATH="$PROJECT_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYSPARK_SUBMIT_ARGS="${PYSPARK_SUBMIT_ARGS:---driver-memory 3g pyspark-shell}"

CLEAN_DIR="${1:-${AIRBNB_CLEAN_DIR:-data/processed/Airbnb_Cleaned_Data_v2}}"
WAREHOUSE_DIR="${AIRBNB_WAREHOUSE_DIR:-data/warehouse/v2}"
SPARK_MASTER="${AIRBNB_SPARK_MASTER:-local[4]}"

.venv/bin/python -m airbnb_warehouse.pipeline \
  --listings "$CLEAN_DIR/listings_clean.csv" \
  --calendar "$CLEAN_DIR/calendar_clean.csv" \
  --reviews "$CLEAN_DIR/reviews_clean.csv" \
  --hosts "$CLEAN_DIR/hosts_clean.csv" \
  --listing-lookup "$CLEAN_DIR/listing_lookup.csv" \
  --output "$WAREHOUSE_DIR" \
  --master "$SPARK_MASTER" \
  --shuffle-partitions "${SPARK_SHUFFLE_PARTITIONS:-24}" \
  "${@:2}"

.venv/bin/python -m airbnb_warehouse.validate --warehouse "$WAREHOUSE_DIR" --master "$SPARK_MASTER"

