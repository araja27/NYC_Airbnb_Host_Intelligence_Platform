"""Stream validated Parquet into a fresh MySQL schema in bounded batches."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path

import pyarrow.dataset as ds
from pymysql import connections

from airbnb_warehouse.load_mysql import DASHBOARD_TABLES, TABLE_ORDER
from airbnb_warehouse.schema_sql import schema_name


_BATCH_NAME = b"airbnb-warehouse-parquet-batch"
_ESCAPES = str.maketrans({"\\": "\\\\", "\0": "\\0", "\n": "\\n", "\r": "\\r", "\t": "\\t", "\x1a": "\\Z"})


class _BufferedBatch:
    """Serve only the active in-memory batch when MySQL asks for local data."""

    def __init__(self, filename, connection):
        self.filename = filename
        self.connection = connection

    def send_data(self):
        connection = self.connection
        buffer = getattr(connection, "_airbnb_publication_batch", None)
        try:
            if self.filename != _BATCH_NAME or buffer is None:
                raise ValueError("MySQL requested something other than the active Parquet batch.")
            packet_size = min(connection.max_allowed_packet, 16 * 1024)
            for offset in range(0, len(buffer), packet_size):
                connection.write_packet(buffer[offset:offset + packet_size])
        finally:
            if connection.open:
                connection.write_packet(b"")


@contextmanager
def _in_memory_sender():
    # Run the publisher in its own process. There is no disk-file fallback.
    original = connections.LoadLocalFile
    connections.LoadLocalFile = _BufferedBatch
    try:
        yield
    finally:
        connections.LoadLocalFile = original


def _field(value):
    if value is None:
        return r"\N"
    if isinstance(value, bool):
        return str(int(value))
    return str(value).translate(_ESCAPES)


def _batch_bytes(batch):
    rows = zip(*(column.to_pylist() for column in batch.columns))
    return ("\n".join("\t".join(map(_field, row)) for row in rows) + "\n").encode("utf-8")


def _remaining_batches(batches, committed_rows: int):
    for batch in batches:
        if not batch.num_rows:
            continue
        if not committed_rows:
            yield batch
            continue
        if committed_rows < batch.num_rows:
            raise ValueError("Existing rows end inside a batch. Check the input files and batch size.")
        committed_rows -= batch.num_rows
    if committed_rows:
        raise ValueError("The table contains more rows than its Parquet input.")


def load_snapshot(connection, warehouse: Path, schema: str, batch_size: int = 25_000, *, resume=False):
    """Load a validated snapshot with a single writer and one commit per batch.

    Resume only after verifying the original input manifest and that the
    interrupted run was the sole writer with the same batch size.
    """
    schema = schema_name(schema)
    if schema.lower() == "airbnb_dw" or batch_size < 1:
        raise ValueError("Use a separate publication schema and a positive batch size.")
    metrics = json.loads((warehouse / "pipeline_metrics.json").read_text(encoding="utf-8"))
    validation = json.loads((warehouse / "validation_report.json").read_text(encoding="utf-8"))
    if not validation["passed"]:
        raise ValueError("Warehouse validation must pass before loading MySQL.")

    tables = list(TABLE_ORDER)
    after_listing = tables.index("dim_listing") + 1
    tables[after_listing:after_listing] = DASHBOARD_TABLES
    datasets = {name: ds.dataset(warehouse / name, format="parquet") for name in tables}
    expected = {name: dataset.count_rows() for name, dataset in datasets.items()}
    if any(expected[name] != size for name, size in metrics["row_counts"].items()):
        raise ValueError("Parquet row totals differ from the warehouse build report.")

    with connection.cursor() as cursor, _in_memory_sender():
        cursor.execute("SELECT DATABASE(), @@SESSION.sql_mode")
        database, modes = cursor.fetchone()
        if database != schema or "NO_BACKSLASH_ESCAPES" in modes.split(","):
            raise ValueError("The connection must use the expected schema and standard MySQL escapes.")

        columns = {}
        committed = {}
        for name in tables:
            if resume:
                cursor.execute(f"SELECT COUNT(*) FROM `{name}`")
                committed[name] = int(cursor.fetchone()[0])
                if committed[name] > expected[name]:
                    raise ValueError(f"Publication table {name} has more rows than the Parquet input.")
            else:
                cursor.execute(f"SELECT 1 FROM `{name}` LIMIT 1")
                if cursor.fetchone() is not None:
                    raise ValueError(f"Publication table {name} is already populated.")
                committed[name] = 0
            cursor.execute(f"SHOW COLUMNS FROM `{name}`")
            columns[name] = [entry[0] for entry in cursor.fetchall()]
            extra = set(datasets[name].schema.names).difference(columns[name])
            if name == "fact_availability":
                extra.difference_update(("calendar_year", "calendar_month"))
            if extra or not set(columns[name]).issubset(datasets[name].schema.names):
                raise ValueError(f"Warehouse columns do not match MySQL table {name}.")

        counts = {}
        for name, dataset in datasets.items():
            count = committed[name]
            if count == expected[name]:
                counts[name] = count
                print(f"Already complete {name}: {count:,}", flush=True)
                continue
            fields = ", ".join(f"`{field}`" for field in columns[name])
            statement = (
                f"LOAD DATA LOCAL INFILE '{_BATCH_NAME.decode()}' INTO TABLE `{name}` "
                "CHARACTER SET utf8mb4 FIELDS TERMINATED BY '\\t' ESCAPED BY '\\\\' "
                f"LINES TERMINATED BY '\\n' ({fields})"
            )
            print(f"Loading {name} ({count:,}/{expected[name]:,} rows already committed)", flush=True)
            batches = dataset.to_batches(columns=columns[name], batch_size=batch_size)
            for batch in _remaining_batches(batches, count):
                connection._airbnb_publication_batch = _batch_bytes(batch)
                connection.begin()
                try:
                    loaded = cursor.execute(statement)
                    warnings = cursor.warning_count
                    if warnings or loaded != batch.num_rows:
                        cursor.execute("SHOW WARNINGS LIMIT 5")
                        codes = [entry[1] for entry in cursor.fetchall()]
                        raise ValueError(f"{name} batch had {warnings} warnings (codes {codes}) and {loaded}/{batch.num_rows} rows.")
                    connection.commit()
                except Exception:
                    if connection.open:
                        connection.rollback()
                    raise
                finally:
                    connection._airbnb_publication_batch = None

                count += loaded
                if count // 250_000 != (count - loaded) // 250_000:
                    print(f"  {name}: {count:,}/{expected[name]:,}", flush=True)

            if count != expected[name]:
                raise ValueError(f"Expected {expected[name]:,} rows in {name}, loaded {count:,}.")
            counts[name] = count
            print(f"Loaded {name}: {count:,}", flush=True)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", required=True, type=Path)
    parser.add_argument("--schema", required=True, type=schema_name)
    parser.add_argument("--host", default=os.environ.get("AIRBNB_RDS_HOST"))
    parser.add_argument("--ca", default=os.environ.get("AIRBNB_RDS_CA"))
    parser.add_argument("--user", default=os.environ.get("AIRBNB_DW_USER"))
    args = parser.parse_args()
    password = os.environ.get("AIRBNB_DW_PASSWORD")
    if not all((args.host, args.ca, args.user, password)):
        parser.error("Provide the warehouse host, CA bundle, writer login, and password environment variable.")

    with _in_memory_sender(), connections.Connection(
        host=args.host, user=args.user, password=password, database=args.schema,
        ssl_ca=args.ca, ssl_verify_cert=True, ssl_verify_identity=True,
        connect_timeout=10, read_timeout=180, write_timeout=90,
        local_infile=True, autocommit=True,
    ) as connection:
        load_snapshot(connection, args.warehouse, args.schema)


if __name__ == "__main__":
    main()
