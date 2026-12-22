#!/usr/bin/env bash
# Send the validated Parquet tables to the configured MySQL database.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

: "${MYSQL_CONNECTOR_JAR:?Set MYSQL_CONNECTOR_JAR to the MySQL Connector/J JAR path}"
: "${AIRBNB_DW_JDBC_URL:?Set AIRBNB_DW_JDBC_URL}"
: "${AIRBNB_DW_USER:?Set AIRBNB_DW_USER}"
: "${AIRBNB_DW_PASSWORD:?Set AIRBNB_DW_PASSWORD}"

export PYSPARK_PYTHON="${PYSPARK_PYTHON:-$PROJECT_ROOT/.venv/bin/python}"
export SPARK_HOME="${SPARK_HOME:-$("$PYSPARK_PYTHON" -c 'import pathlib, pyspark; print(pathlib.Path(pyspark.__file__).parent)')}"

.venv/bin/spark-submit \
  --master "${AIRBNB_SPARK_MASTER:-local[4]}" \
  --driver-memory "${AIRBNB_SPARK_DRIVER_MEMORY:-3g}" \
  --jars "$MYSQL_CONNECTOR_JAR" \
  src/airbnb_warehouse/load_mysql.py \
  --warehouse "${AIRBNB_WAREHOUSE_DIR:-data/warehouse/v2}" \
  --jdbc-url "$AIRBNB_DW_JDBC_URL" \
  --jdbc-user "$AIRBNB_DW_USER" \
  "$@"

