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
