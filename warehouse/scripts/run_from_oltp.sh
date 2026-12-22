#!/usr/bin/env bash
# Pull the source RDS snapshot, stage it, then build and check the warehouse.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"
if [[ $# -ne 2 ]]; then
  printf '%s\n' 'Usage: ./scripts/run_from_oltp.sh <new staging URI> <new local warehouse path>' >&2
  exit 2
fi

stage_root="$1"
warehouse_dir="$2"
if [[ -e "$warehouse_dir" || -e "$warehouse_dir-extraction.json" ]]; then
  printf '%s\n' 'Choose a new warehouse output path to preserve prior results.' >&2
  exit 2
fi

: "${MYSQL_CONNECTOR_JAR:?Set MYSQL_CONNECTOR_JAR to the Connector/J JAR path}"
: "${AIRBNB_OLTP_JDBC_URL:?Set AIRBNB_OLTP_JDBC_URL}"
: "${AIRBNB_OLTP_USER:?Set AIRBNB_OLTP_USER}"
: "${AIRBNB_OLTP_PASSWORD:?Set AIRBNB_OLTP_PASSWORD}"

export PYTHONPATH="$PROJECT_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export PYSPARK_PYTHON="${PYSPARK_PYTHON:-$PROJECT_ROOT/.venv/bin/python}"
export SPARK_HOME="${SPARK_HOME:-$("$PYSPARK_PYTHON" -c 'import pathlib, pyspark; print(pathlib.Path(pyspark.__file__).parent)')}"
spark_master="${AIRBNB_SPARK_MASTER:-local[2]}"

.venv/bin/spark-submit \
  --master "$spark_master" --driver-memory "${AIRBNB_SPARK_DRIVER_MEMORY:-3g}" \
  --jars "$MYSQL_CONNECTOR_JAR" src/airbnb_warehouse/extract_oltp.py \
  --master "$spark_master" --staging-root "$stage_root" \
  --audit "$warehouse_dir-extraction.json" \
  --read-connections "${AIRBNB_OLTP_READ_CONNECTIONS:-1}" \
  --listings-per-partition "${AIRBNB_OLTP_LISTINGS_PER_PARTITION:-750}"

# Transformation and validation only need the staged copy.
unset AIRBNB_OLTP_PASSWORD
export PYSPARK_SUBMIT_ARGS="${PYSPARK_SUBMIT_ARGS:---driver-memory 3g pyspark-shell}"
.venv/bin/python -m airbnb_warehouse.pipeline \
  --master "$spark_master" --staging-root "$stage_root" \
  --source-snapshot "${AIRBNB_OLTP_SNAPSHOT:-Custom MySQL snapshot}" \
  --output "$warehouse_dir"
.venv/bin/python -m airbnb_warehouse.validate --master "$spark_master" --warehouse "$warehouse_dir"
