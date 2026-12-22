from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pyarrow as pa
import pytest

from airbnb_warehouse.load_mysql_bulk import _BATCH_NAME, _BufferedBatch, _batch_bytes, _remaining_batches


def test_batch_preserves_exact_values_and_escapes_mysql_delimiters():
    batch = pa.record_batch({
        "listing_key": [9007199254740993],
        "description": ["café\tA\n\\N\0"],
        "date": [date(2026, 9, 14)],
        "active": [True],
        "price": [Decimal("98.43")],
        "optional": [None],
    })

    assert _batch_bytes(batch) == "9007199254740993\tcafé\\tA\\n\\\\N\\0\t2026-09-14\t1\t98.43\t\\N\n".encode()


def test_sender_rejects_a_different_batch_name():
    packets = []
    connection = SimpleNamespace(open=True, max_allowed_packet=8192, write_packet=packets.append,
                                 _airbnb_publication_batch=b"staged data")
    with pytest.raises(ValueError, match="active Parquet batch"):
        _BufferedBatch(b"unexpected-name", connection).send_data()
    assert packets == [b""]

    packets.clear()
    _BufferedBatch(_BATCH_NAME, connection).send_data()
    assert packets == [b"staged data", b""]


def test_resume_skips_only_whole_committed_batches():
    first = pa.record_batch({"listing_key": [1, 2]})
    second = pa.record_batch({"listing_key": [3]})
    assert list(_remaining_batches([first, second], 2)) == [second]
    with pytest.raises(ValueError, match="inside a batch"):
        list(_remaining_batches([first, second], 1))
