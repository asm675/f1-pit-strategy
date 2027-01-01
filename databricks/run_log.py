"""Describe what happened to each raw file in a load, for the run log table."""

import json
from pathlib import Path

RUN_LOG_COLUMNS = """run_id string, session_key int, endpoint string, file_path string, records_in int,
records_out int, started_at timestamp, completed_at timestamp, status string, error_message string"""


def read_records(path):
    """Return the file's records, or None if it isn't a JSON list with something in it."""
    try:
        records = json.loads(Path(path).read_bytes())
    except ValueError:
        return None
    return records if isinstance(records, list) and records else None


def log_entry(path, records, records_out, error=None):
    """Compare a file with the rows that reached the table. A file counts as loaded only if they match."""
    records_in = None if records is None else len(records)
    loaded = records_in is not None and records_in == records_out
    if loaded:
        message = None
    elif records is None:
        message = "not a JSON list of records"
    else:
        message = error or f"{records_in} records in the file but {records_out} in the table"
    return {
        # meetings cover a whole weekend, so they have no session_key
        "session_key": records[0].get("session_key") if records else None,
        "endpoint": Path(path).parent.name,
        "file_path": str(path),
        "records_in": records_in,
        "records_out": records_out,
        "status": "success" if loaded else "failed",
        "error_message": message,
    }
