"""Render the existing warehouse SQL for a separately named MySQL database."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


SQL_DIR = Path(__file__).resolve().parents[2] / "sql"
TEMPLATES = {
    "tables": "mysql_star_schema.sql",
    "views": "analytics_views.sql",
    "host-analytics-tables": "host_analytics_warehouse_tables.sql",
    "host-analytics-views": "host_analytics_warehouse_views.sql",
    "listing-detail-tables": "listing_detail_tables.sql",
    "listing-detail-views": "listing_detail_views.sql",
}


def schema_name(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", value):
        raise argparse.ArgumentTypeError(
            "Use up to 64 letters, digits, and underscores, starting with a letter or underscore."
        )
    return value


def render_sql(kind: str, schema: str) -> str:
    schema = schema_name(schema)
    template = (SQL_DIR / TEMPLATES[kind]).read_text(encoding="utf-8")
    default_use = "USE airbnb_dw;"
    if template.count(default_use) != 1:
        raise ValueError("Expected the template to select the default database exactly once.")
    script = template.replace(default_use, f"USE `{schema}`;")

    if kind == "tables":
        default_create = "CREATE DATABASE IF NOT EXISTS airbnb_dw"
        if not script.startswith(default_create + "\n"):
            raise ValueError("Expected the table template to create the default database first.")
        # Fail if this database already exists so a fresh load cannot reuse old tables.
        script = script.replace(default_create, f"CREATE DATABASE `{schema}`", 1)
    return script


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, type=schema_name)
    parser.add_argument("kind", choices=TEMPLATES, help="Print SQL for new tables or dashboard views")
    args = parser.parse_args()
    print(render_sql(args.kind, args.schema), end="")


if __name__ == "__main__":
    main()
