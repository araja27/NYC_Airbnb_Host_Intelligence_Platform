"""Export source listing estimates and detailed ratings for the dashboard."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


RATING_FIELDS = (
    "review_scores_rating",
    "review_scores_accuracy",
    "review_scores_cleanliness",
    "review_scores_checkin",
    "review_scores_communication",
    "review_scores_location",
    "review_scores_value",
)
ESTIMATE_FIELDS = ("estimated_occupancy_l365d", "estimated_revenue_l365d")


def export_metrics(
    groups: dict[tuple[str, str], list[dict[str, str]]],
    metrics: tuple[str, ...],
    output: Path,
) -> None:
    columns = ["borough", "room_type", "listing_count"]
    for field in metrics:
        columns.extend((f"{field}_count", f"average_{field}"))

    with output.open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(columns)
        for (borough, room_type), listings in sorted(groups.items()):
            row = [borough, room_type, len(listings)]
            for field in metrics:
                values = [
                    Decimal(listing[field]) for listing in listings if listing[field].strip()
                ]
                average = round(sum(values) / len(values), 2) if values else ""
                row.extend((len(values), average))
            writer.writerow(row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("listings", type=Path, help="Path to the source listings_clean.csv")
    parser.add_argument("--output", type=Path, default=Path("data/warehouse/v2/insights"))
    args = parser.parse_args()

    groups = defaultdict(list)
    required = {"borough", "room_type", *ESTIMATE_FIELDS, *RATING_FIELDS}
    with args.listings.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing cleaned listing columns: {', '.join(sorted(missing))}")
        for listing in reader:
            group = (listing["borough"], listing["room_type"])
            groups[group].append({field: listing[field] for field in required})

    args.output.mkdir(parents=True, exist_ok=True)
    export_metrics(groups, ESTIMATE_FIELDS, args.output / "source_estimates_by_borough_room.csv")
    export_metrics(groups, RATING_FIELDS, args.output / "detailed_ratings_by_borough_room.csv")
    print(f"Exported estimates and ratings for {len(groups)} borough and room-type groups.")


if __name__ == "__main__":
    main()
