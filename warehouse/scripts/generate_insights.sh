#!/usr/bin/env bash
# Export the dashboard CSVs from the local Parquet warehouse.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

export PYTHONPATH="$PROJECT_ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
WAREHOUSE_DIR="${AIRBNB_WAREHOUSE_DIR:-data/warehouse/v2}"
.venv/bin/python -m airbnb_warehouse.insights \
  --warehouse "$WAREHOUSE_DIR" \
  --output "$WAREHOUSE_DIR/insights" \
  --master "${AIRBNB_SPARK_MASTER:-local[4]}"

