from run_log import log_entry, read_records

RECORDS = [{"session_key": 10006, "lap_number": 1}, {"session_key": 10006, "lap_number": 2}]


def outcome(*args):
    entry = log_entry("/raw/laps/10006.json", *args)
    return entry["records_in"], entry["records_out"], entry["status"], entry["error_message"]


def test_a_file_with_every_record_loaded_is_a_success():
    entry = log_entry("/raw/laps/10006.json", RECORDS, 2)
    assert (entry["session_key"], entry["endpoint"], entry["status"]) == (10006, "laps", "success")
    # another file's error doesn't make a loaded file a failure
    assert outcome(RECORDS, 2, "some error") == (2, 2, "success", None)


def test_a_file_that_was_not_fully_loaded_is_a_failure():
    assert outcome(RECORDS, 1) == (2, 1, "failed", "2 records in the file but 1 in the table")
    assert outcome(RECORDS, 0, "new field") == (2, 0, "failed", "new field")
    assert outcome(None, 0, "another file") == (None, 0, "failed", "not a JSON list of records")


def test_meetings_have_no_session_key():
    assert log_entry("/raw/meetings/1256.json", [{"meeting_key": 1256}], 1)["session_key"] is None


def test_read_records_rejects_broken_and_empty_files(tmp_path):
    path = tmp_path / "file.json"
    for content, expected in ((b'[{"a": 1}]', [{"a": 1}]), (b'[{"a": 1', None), (b"[]", None), (b'{"a": 1}', None)):
        path.write_bytes(content)
        assert read_records(path) == expected
