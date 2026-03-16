import sqlite3
import os
import requests
import pandas as pd
import db

DOL_URL = (
    "https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/"
    "LCA_Disclosure_Data_FY2024_Q2.xlsx"
)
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
DEFAULT_DB_PATH = "h1b.db"
LOCAL_EXCEL = "lca_data.xlsx"


def validate_columns(df: pd.DataFrame) -> None:
    """Raise ValueError listing any required columns missing from the DataFrame."""
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            f"DOL file is missing expected columns: {', '.join(missing)}. "
            "The DOL may have changed column names. Check the file and update REQUIRED_COLUMNS."
        )


def _coerce(val):
    """Convert pandas NaN to None so SQLite stores NULL, not float('nan')."""
    return None if pd.isna(val) else val


def insert_data(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    """Insert H-1B rows from df into the lca_applications table."""
    h1b = df[df["VISA_CLASS"].str.strip().str.upper() == "H-1B"].copy()
    rows = []
    for _, row in h1b.iterrows():
        employer = _coerce(row["EMPLOYER_NAME"])
        if employer is None:
            continue  # skip rows with blank employer name (would violate NOT NULL)
        rows.append((
            employer,
            _coerce(row["JOB_TITLE"]),
            _coerce(row["WORKSITE_CITY"]),
            _coerce(row["WORKSITE_STATE"]),
            _coerce(row["CASE_STATUS"]),
            _coerce(row["WAGE_RATE_OF_PAY_FROM"]),
            _coerce(row["WAGE_UNIT_OF_PAY"]),
        ))
    conn.executemany(
        "INSERT INTO lca_applications "
        "(employer_name, job_title, worksite_city, worksite_state, case_status, wage, wage_unit) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    print(f"Inserted {len(rows):,} H-1B records into the database.")


def download_excel(url: str, dest: str) -> None:
    """Download the DOL Excel file to dest. Raises RuntimeError on failure."""
    print(f"Downloading DOL data from:\n  {url}")
    try:
        response = requests.get(url, timeout=120)
        response.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(
            f"Failed to download DOL data: {e}\n"
            f"You can download the file manually from:\n  {url}\n"
            f"Then save it as '{dest}' and re-run this script."
        ) from e
    with open(dest, "wb") as f:
        f.write(response.content)
    print(f"Saved to {dest} ({len(response.content) / 1_000_000:.1f} MB)")


def main(db_path: str = DEFAULT_DB_PATH, excel_path: str = LOCAL_EXCEL) -> None:
    if not os.path.exists(excel_path):
        download_excel(DOL_URL, excel_path)
    else:
        print(f"Using existing file: {excel_path}")

    print("Reading Excel file (this may take a minute)...")
    df = pd.read_excel(excel_path, engine="openpyxl")
    validate_columns(df)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    db.init_db(conn)
    insert_data(conn, df)
    conn.close()
    print(f"Database ready: {db_path}")


if __name__ == "__main__":
    main()
