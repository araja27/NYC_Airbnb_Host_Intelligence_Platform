#!/usr/bin/env bash
# Get the original Inside Airbnb files used to make the cleaned CSVs.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAW_DIR="$PROJECT_ROOT/data"
BASE_URL="https://data.insideairbnb.com/united-states/ny/new-york-city/2026-09-14"

mkdir -p "$RAW_DIR"

download() {
  local source_url="$1"
  local destination="$2"
  if [[ -s "$destination" ]]; then
    printf 'Already present: %s\n' "$destination"
    return
  fi
  curl -L --fail --retry 3 --output "$destination.part" "$source_url"
  mv "$destination.part" "$destination"
}

download "$BASE_URL/data/listings.csv.gz" "$RAW_DIR/listings.csv.gz"
download "$BASE_URL/data/calendar.csv.gz" "$RAW_DIR/calendar.csv.gz"
download "$BASE_URL/data/reviews.csv.gz" "$RAW_DIR/reviews.csv.gz"
download "$BASE_URL/visualisations/neighbourhoods.geojson" "$RAW_DIR/neighbourhoods.geojson"

