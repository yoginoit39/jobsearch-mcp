import sqlite3


def init_db(conn: sqlite3.Connection) -> None:
    """Drop and recreate the lca_applications table and indexes."""
    conn.execute("DROP TABLE IF EXISTS lca_applications")
    conn.execute("""
        CREATE TABLE lca_applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employer_name TEXT NOT NULL,
            job_title TEXT,
            worksite_city TEXT,
            worksite_state TEXT,
            case_status TEXT,
            wage REAL,
            wage_unit TEXT
        )
    """)
    conn.execute("CREATE INDEX idx_employer ON lca_applications(employer_name)")
    conn.execute("CREATE INDEX idx_state ON lca_applications(worksite_state)")
    conn.execute("CREATE INDEX idx_job_title ON lca_applications(job_title)")
    conn.commit()


def query_lookup_company(conn: sqlite3.Connection, company_name: str) -> dict:
    """Check if a company sponsors H1Bs. Returns single match, candidates list, or no-match."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT employer_name,
               SUM(CASE WHEN case_status = 'Certified' THEN 1 ELSE 0 END) AS certified,
               SUM(CASE WHEN case_status = 'Denied'    THEN 1 ELSE 0 END) AS denied,
               SUM(CASE WHEN case_status = 'Withdrawn' THEN 1 ELSE 0 END) AS withdrawn
        FROM lca_applications
        WHERE lower(employer_name) LIKE lower(?)
        GROUP BY employer_name
        ORDER BY (certified + denied + withdrawn) DESC
        """,
        (f"%{company_name}%",),
    ).fetchall()

    if not rows:
        return {"sponsors": False, "message": f"No H1B records found for '{company_name}'."}

    if len(rows) > 1:
        return {
            "sponsors": None,
            "message": f"Multiple companies matched '{company_name}'. Please specify:",
            "candidates": [row["employer_name"] for row in rows],
        }

    row = rows[0]
    certified = row["certified"]
    denied = row["denied"]
    withdrawn = row["withdrawn"]
    # total_applications = certified + denied + withdrawn (per spec)
    total = certified + denied + withdrawn
    return {
        "company": row["employer_name"],
        "sponsors": True,
        "total_applications": total,
        "certified": certified,
        "denied": denied,
        "withdrawn": withdrawn,
    }
