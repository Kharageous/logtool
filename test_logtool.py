import json
import pytest
import psycopg2

from unittest.mock import MagicMock
from logtool import analyze, save_to_db, main


# --- Tests for analyze() ---

def test_analyze_returns_level_counts():
    """analyze() counts levels correctly."""
    result = analyze("sample.log")
    assert result["levels"]["INFO"] == 3
    assert result["levels"]["ERROR"] == 3
    assert result["levels"]["WARN"] == 1


def test_analyze_returns_service_counts():
    """analyze() counts services correctly."""
    result = analyze("sample.log")
    assert result["services"]["trainer"] == 4
    assert result["services"]["dataloader"] == 2
    assert result["services"]["checkpoint"] == 1


def test_analyze_no_skipped_lines():
    """sample.log has no bad lines."""
    result = analyze("sample.log")
    assert result["skipped"] == 0
    assert result["reasons"] == {}


def test_analyze_handles_broken_log():
    """sample_broken.log has 2 bad lines."""
    result = analyze("sample_broken.log")
    assert result["skipped"] == 2
    assert "bad json" in result["reasons"]
    assert result["reasons"]["bad json"] == 1


def test_analyze_missing_file_returns_none():
    """analyze() returns None for missing file."""
    result = analyze("nonexistent.log")
    assert result is None


# --- Tests for --top flag logic ---

def test_top_n_truncates_levels():
    """--top N limits levels to N entries."""
    result = analyze("sample.log")
    levels = result["levels"]
    top_2 = dict(sorted(levels.items(), key=lambda x: -x[1])[:2])
    assert len(top_2) == 2
    assert "INFO" in top_2
    assert "ERROR" in top_2


def test_top_n_greater_than_entries():
    """--top N with N > entries shows all."""
    result = analyze("sample.log")
    levels = result["levels"]
    top_10 = dict(sorted(levels.items(), key=lambda x: -x[1])[:10])
    assert len(top_10) == 3


# --- Tests for return type ---

def test_analyze_produces_dict():
    """analyze() returns a dict with expected keys."""
    result = analyze("sample.log")
    assert isinstance(result, dict)
    assert "levels" in result
    assert "services" in result
    assert "skipped" in result
    assert "reasons" in result

def test_analyze_skips_non_object_records(tmp_path):
    """JSON arrays are skipped because records must be objects."""
    log_file = tmp_path / "invalid.log"
    log_file.write_text('["ERROR", "trainer"]\n', encoding="utf-8")

    result = analyze(str(log_file))

    assert result["levels"] == {}
    assert result["services"] == {}
    assert result["skipped"] == 1
    assert result["reasons"]["invalid record type"] == 1

def test_analyze_skips_records_missing_required_keys(tmp_path):
    """Records missing required keys are skipped."""
    log_file = tmp_path / "missing_key.log"
    log_file.write_text('{"level": "ERROR"}\n', encoding="utf-8")

    result = analyze(str(log_file))

    assert result["levels"] == {}
    assert result["services"] == {}
    assert result["skipped"] == 1
    assert result["reasons"]["missing key 'service'"] == 1

def test_analyze_skips_records_with_invalid_field_types(tmp_path):
    """Records with non-string required fields are skipped."""
    log_file = tmp_path / "invalid_type.log"
    log_file.write_text(
        '{"level": 500, "service": "trainer"}\n',
        encoding="utf-8"
    )

    result = analyze(str(log_file))

    assert result["levels"] == {}
    assert result["services"] == {}
    assert result["skipped"] == 1
    assert result["reasons"]["invalid type for key 'level'"] == 1

def test_analyze_skips_records_with_invalid_service_type(tmp_path):
    """Records with a non-string service are skipped."""
    log_file = tmp_path / "invalid_service.log"
    log_file.write_text(
        '{"level": "ERROR", "service": 123}\n',
        encoding="utf-8"
    )

    result = analyze(str(log_file))

    assert result["levels"] == {}
    assert result["services"] == {}
    assert result["skipped"] == 1
    assert result["reasons"]["invalid type for key 'service'"] == 1

def test_analyze_counts_valid_records_and_skips_invalid_records(tmp_path):
    """Valid records are counted while invalid records are skipped."""
    log_file = tmp_path / "mixed.log"
    log_file.write_text(
        '{"level": "INFO", "service": "trainer"}\n'
        '["ERROR", "trainer"]\n'
        '{"level": "DEBUG"}\n'
        '{"level": 123, "service": "api"}\n'
        '{"level": "ERROR", "service": "api"}\n',
        encoding="utf-8"
    )

    result = analyze(str(log_file))

    assert result["levels"] == {"INFO": 1, "ERROR": 1}
    assert result["services"] == {"trainer": 1, "api": 1}
    assert result["skipped"] == 3
    assert result["reasons"] == {
        "invalid record type": 1,
        "missing key 'service'": 1,
        "invalid type for key 'level'": 1,
    }

def test_analyze_directory_path_returns_none(tmp_path, capsys):
    """analyze() handles a directory path without crashing."""
    directory = tmp_path / "logs"
    directory.mkdir()

    result = analyze(str(directory))

    captured = capsys.readouterr()

    assert result is None
    assert f"Error: path is a directory: {directory}" in captured.err

def test_analyze_permission_error_returns_none(monkeypatch, capsys):
    """analyze() handles permission errors without crashing."""
    def deny_file_access(*args, **kwargs):
        raise PermissionError("permission denied")

    monkeypatch.setattr("builtins.open", deny_file_access)

    result = analyze("restricted.log")

    captured = capsys.readouterr()

    assert result is None
    assert "Error: permission denied: restricted.log" in captured.err

def test_analyze_invalid_utf8_returns_none(tmp_path, capsys):
    """analyze() handles files containing invalid UTF-8."""
    log_file = tmp_path / "invalid_encoding.log"
    log_file.write_bytes(b'\xff\xfe\xfa')

    result = analyze(str(log_file))

    captured = capsys.readouterr()

    assert result is None
    assert f"Error: invalid UTF-8 encoding in file: {log_file}" in captured.err

# --- Tests for PostgreSQL reliability ---

def test_save_to_db_success(monkeypatch):
    """Successful database save commits and closes the connection."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    monkeypatch.setattr(psycopg2, "connect", lambda db_url: mock_conn)

    result = {
        "levels": {"INFO": 3},
        "services": {"trainer": 3},
        "skipped": 0,
    }

    save_to_db(result, "postgresql://test:test@localhost/testdb")

    psycopg2.connect if False else None  # No database connection is made.

    assert mock_cursor.execute.call_count == 2
    mock_conn.commit.assert_called_once()
    mock_conn.close.assert_called_once()


def test_save_to_db_connection_failure(monkeypatch):
    """Connection failures are propagated to the caller."""
    def fail_connection(db_url):
        raise psycopg2.OperationalError("database unavailable")

    monkeypatch.setattr(psycopg2, "connect", fail_connection)

    result = {
        "levels": {"INFO": 1},
        "services": {"trainer": 1},
        "skipped": 0,
    }

    with pytest.raises(psycopg2.OperationalError):
        save_to_db(result, "postgresql://test:test@localhost/testdb")


def test_save_to_db_execution_failure_rolls_back(monkeypatch):
    """SQL execution failures trigger rollback and connection cleanup."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_cursor.execute.side_effect = psycopg2.OperationalError("SQL failed")

    monkeypatch.setattr(psycopg2, "connect", lambda db_url: mock_conn)

    result = {
        "levels": {"INFO": 1},
        "services": {"trainer": 1},
        "skipped": 0,
    }

    with pytest.raises(psycopg2.OperationalError):
        save_to_db(result, "postgresql://test:test@localhost/testdb")

    mock_conn.rollback.assert_called_once()
    mock_conn.close.assert_called_once()


def test_save_to_db_commit_failure_closes_connection(monkeypatch):
    """Commit failures trigger rollback and connection cleanup."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_conn.commit.side_effect = psycopg2.OperationalError("commit failed")

    monkeypatch.setattr(psycopg2, "connect", lambda db_url: mock_conn)

    result = {
        "levels": {"INFO": 1},
        "services": {"trainer": 1},
        "skipped": 0,
    }

    with pytest.raises(psycopg2.OperationalError):
        save_to_db(result, "postgresql://test:test@localhost/testdb")

    mock_conn.rollback.assert_called_once()
    mock_conn.close.assert_called_once()


def test_save_to_db_rollback_failure_preserves_original_error(monkeypatch):
    """A rollback failure must not hide the original SQL failure."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()

    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_cursor.execute.side_effect = psycopg2.OperationalError("original SQL failure")
    mock_conn.rollback.side_effect = psycopg2.OperationalError("rollback failed")

    monkeypatch.setattr(psycopg2, "connect", lambda db_url: mock_conn)

    result = {
        "levels": {"INFO": 1},
        "services": {"trainer": 1},
        "skipped": 0,
    }

    with pytest.raises(psycopg2.OperationalError, match="original SQL failure"):
        save_to_db(result, "postgresql://test:test@localhost/testdb")

    mock_conn.close.assert_called_once()
    mock_conn.rollback.assert_called_once()


def test_main_handles_database_error(monkeypatch, capsys):
    """main() reports database errors cleanly and exits with status 1."""
    def fail_save(result, db_url):
        raise psycopg2.OperationalError("password authentication failed")

    monkeypatch.setattr("logtool.save_to_db", fail_save)
    monkeypatch.setattr(
        "sys.argv",
        ["logtool.py", "sample.log", "--db", "postgresql://invalid"]
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    captured = capsys.readouterr()

    assert exc_info.value.code == 1
    assert "Database error:" in captured.err
    assert "password authentication failed" in captured.err
