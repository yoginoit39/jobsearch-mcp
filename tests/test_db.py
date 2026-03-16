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


def test_get_company_stats_approval_rate(conn_with_data):
    # Google LLC: 2 certified, 1 denied, 0 withdrawn
    # approval_rate = 2 / (2 + 1) = 66.7%
    result = db.query_company_stats(conn_with_data, "Google LLC")
    assert result["approval_rate"] == "66.7%"
    assert result["certified"] == 2
    assert result["denied"] == 1
    assert result["withdrawn"] == 0


def test_get_company_stats_top_roles(conn_with_data):
    result = db.query_company_stats(conn_with_data, "Google LLC")
    assert "Software Engineer" in result["top_roles"]
    assert len(result["top_roles"]) <= 5


def test_get_company_stats_avg_annual_wage(conn_with_data):
    result = db.query_company_stats(conn_with_data, "Google LLC")
    assert result["avg_annual_wage"] is not None
    amazon_result = db.query_company_stats(conn_with_data, "Amazon.com Services LLC")
    assert amazon_result["avg_annual_wage"] is not None


def test_get_company_stats_avg_annual_wage_null_when_hourly_only(conn):
    """avg_annual_wage must be None when company has only hourly-rate records."""
    db.init_db(conn)
    conn.execute(
        "INSERT INTO lca_applications "
        "(employer_name, job_title, worksite_state, case_status, wage, wage_unit) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("Hourly Corp", "Contractor", "TX", "Certified", 45.0, "Hour"),
    )
    conn.commit()
    result = db.query_company_stats(conn, "Hourly Corp")
    assert result["avg_annual_wage"] is None, "Should be None when no Year-unit records exist"


def test_get_company_stats_includes_avg_wage_note(conn_with_data):
    result = db.query_company_stats(conn_with_data, "Google LLC")
    assert "avg_wage_note" in result
    assert "Annual wages only" in result["avg_wage_note"]


def test_get_company_stats_states(conn_with_data):
    result = db.query_company_stats(conn_with_data, "Google LLC")
    assert "CA" in result["states_present"]
    assert "WA" in result["states_present"]
    assert "NY" in result["states_present"]
    assert result["states_present"] == sorted(result["states_present"])


def test_get_company_stats_no_match(conn_with_data):
    result = db.query_company_stats(conn_with_data, "NonExistentCorp XYZ")
    assert result["sponsors"] is False


def test_get_company_stats_multiple_matches(conn_with_data):
    result = db.query_company_stats(conn_with_data, "Google")
    assert result["sponsors"] is None
    assert "candidates" in result


def test_search_sponsors_by_state(conn_with_data):
    result = db.query_search_sponsors(conn_with_data, state="WA")
    companies = [r["company"] for r in result["results"]]
    assert "Google LLC" in companies
    assert "Amazon.com Services LLC" in companies
    assert result["filters_applied"]["state"] == "WA"
    assert result["total_count"] >= 2
    assert result["returned_count"] == len(result["results"])


def test_search_sponsors_by_job_title(conn_with_data):
    result = db.query_search_sponsors(conn_with_data, job_title="Engineer")
    companies = [r["company"] for r in result["results"]]
    assert len(companies) > 0
    for r in result["results"]:
        assert "company" in r
        assert "applications" in r
        assert "approval_rate" in r


def test_search_sponsors_no_filters_returns_error(conn_with_data):
    result = db.query_search_sponsors(conn_with_data)
    assert "error" in result


def test_search_sponsors_limit_capped_at_50(conn_with_data):
    result = db.query_search_sponsors(conn_with_data, state="WA", limit=200)
    assert result["returned_count"] <= 50


def test_search_sponsors_limit_zero_defaults_to_10(conn_with_data):
    result = db.query_search_sponsors(conn_with_data, state="WA", limit=0)
    assert result["returned_count"] <= 10


def test_search_sponsors_results_sorted_by_applications(conn_with_data):
    result = db.query_search_sponsors(conn_with_data, state="WA")
    apps = [r["applications"] for r in result["results"]]
    assert apps == sorted(apps, reverse=True)
