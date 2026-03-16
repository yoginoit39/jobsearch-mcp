import sqlite3
import pandas as pd
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import loader
import db


REQUIRED_COLUMNS = [
    "EMPLOYER_NAME",
    "JOB_TITLE",
    "WORKSITE_CITY",
    "WORKSITE_STATE",
    "VISA_CLASS",
    "CASE_STATUS",
    "WAGE_RATE_OF_PAY_FROM",
    "WAGE_UNIT_OF_PAY",
]


def make_df(**overrides):
    """Build a minimal valid DataFrame for testing."""
    data = {col: ["Test Value"] for col in REQUIRED_COLUMNS}
    data["VISA_CLASS"] = ["H-1B"]
    data["CASE_STATUS"] = ["Certified"]
    data["WAGE_RATE_OF_PAY_FROM"] = [150000.0]
    data["WAGE_UNIT_OF_PAY"] = ["Year"]
    data.update(overrides)
    return pd.DataFrame(data)


def test_validate_columns_passes_with_all_columns():
    df = make_df()
    loader.validate_columns(df)


def test_validate_columns_raises_on_missing_column():
    df = make_df()
    df = df.drop(columns=["EMPLOYER_NAME"])
    with pytest.raises(ValueError, match="EMPLOYER_NAME"):
        loader.validate_columns(df)


def test_validate_columns_raises_listing_all_missing():
    df = make_df()
    df = df.drop(columns=["EMPLOYER_NAME", "JOB_TITLE"])
    with pytest.raises(ValueError) as exc_info:
        loader.validate_columns(df)
    assert "EMPLOYER_NAME" in str(exc_info.value)
    assert "JOB_TITLE" in str(exc_info.value)


def test_insert_data_filters_to_h1b_only():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_db(conn)
    df = make_df()
    extra = make_df(VISA_CLASS=["H-2B"], EMPLOYER_NAME=["Other Corp"])
    combined = pd.concat([df, extra], ignore_index=True)
    loader.insert_data(conn, combined)
    count = conn.execute("SELECT COUNT(*) FROM lca_applications").fetchone()[0]
    assert count == 1, "Only H-1B records should be inserted"


def test_insert_data_coerces_nan_to_none():
    """NaN values from Excel blanks must be stored as NULL in SQLite, not float('nan')."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_db(conn)
    df = make_df(WAGE_RATE_OF_PAY_FROM=[float("nan")], JOB_TITLE=[float("nan")])
    loader.insert_data(conn, df)
    row = conn.execute("SELECT wage, job_title FROM lca_applications").fetchone()
    assert row["wage"] is None, "NaN wage should be stored as NULL"
    assert row["job_title"] is None, "NaN job_title should be stored as NULL"


def test_insert_data_maps_columns_correctly():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_db(conn)
    df = make_df(
        EMPLOYER_NAME=["Acme Corp"],
        JOB_TITLE=["Software Engineer"],
        WORKSITE_CITY=["Austin"],
        WORKSITE_STATE=["TX"],
        CASE_STATUS=["Certified"],
        WAGE_RATE_OF_PAY_FROM=[180000.0],
        WAGE_UNIT_OF_PAY=["Year"],
    )
    loader.insert_data(conn, df)
    row = conn.execute("SELECT * FROM lca_applications").fetchone()
    assert row["employer_name"] == "Acme Corp"
    assert row["job_title"] == "Software Engineer"
    assert row["worksite_state"] == "TX"
    assert row["wage"] == 180000.0
    assert row["wage_unit"] == "Year"
