import sqlite3
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import db


@pytest.fixture
def conn():
    """In-memory SQLite connection, reset for each test."""
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    yield connection
    connection.close()


def test_init_db_creates_table(conn):
    db.init_db(conn)
    result = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='lca_applications'"
    ).fetchone()
    assert result is not None, "lca_applications table should exist after init_db"


def test_init_db_creates_indexes(conn):
    db.init_db(conn)
    indexes = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    ).fetchall()
    index_names = [row["name"] for row in indexes]
    assert "idx_employer" in index_names
    assert "idx_state" in index_names
    assert "idx_job_title" in index_names


def test_init_db_drops_and_recreates(conn):
    db.init_db(conn)
    conn.execute(
        "INSERT INTO lca_applications (employer_name, case_status) VALUES (?, ?)",
        ("Test Corp", "Certified"),
    )
    conn.commit()
    db.init_db(conn)
    count = conn.execute("SELECT COUNT(*) FROM lca_applications").fetchone()[0]
    assert count == 0, "init_db should drop and recreate the table, leaving it empty"
