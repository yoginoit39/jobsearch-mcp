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


@pytest.fixture
def conn_with_data(conn):
    """In-memory DB pre-populated with sample H1B data."""
    db.init_db(conn)
    rows = [
        ("Google LLC", "Software Engineer", "Mountain View", "CA", "Certified", 180000.0, "Year"),
        ("Google LLC", "Data Scientist", "Seattle", "WA", "Certified", 175000.0, "Year"),
        ("Google LLC", "Product Manager", "New York", "NY", "Denied", 160000.0, "Year"),
        ("Google Cloud Inc", "DevOps Engineer", "Austin", "TX", "Certified", 155000.0, "Year"),
        ("Amazon.com Services LLC", "SDE II", "Seattle", "WA", "Certified", 165000.0, "Hour"),
        ("Amazon.com Services LLC", "SDE II", "Seattle", "WA", "Withdrawn", 165000.0, "Year"),
    ]
    conn.executemany(
        "INSERT INTO lca_applications "
        "(employer_name, job_title, worksite_city, worksite_state, case_status, wage, wage_unit) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return conn


def test_lookup_company_single_match(conn_with_data):
    result = db.query_lookup_company(conn_with_data, "Amazon")
    assert result["sponsors"] is True
    assert result["company"] == "Amazon.com Services LLC"
    assert result["certified"] == 1
    assert result["denied"] == 0
    assert result["withdrawn"] == 1
    assert result["total_applications"] == 2


def test_lookup_company_multiple_matches(conn_with_data):
    result = db.query_lookup_company(conn_with_data, "Google")
    assert result["sponsors"] is None
    assert "candidates" in result
    assert "Google LLC" in result["candidates"]
    assert "Google Cloud Inc" in result["candidates"]


def test_lookup_company_no_match(conn_with_data):
    result = db.query_lookup_company(conn_with_data, "NonExistentCorp XYZ")
    assert result["sponsors"] is False
    assert "message" in result
