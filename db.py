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


def query_company_stats(conn: sqlite3.Connection, company_name: str) -> dict:
    """Return detailed H1B stats for a company. Uses same multi/no-match logic as lookup_company."""
    lookup = query_lookup_company(conn, company_name)
    if lookup.get("sponsors") is not True:
        return lookup

    exact_name = lookup["company"]

    # Top 5 roles by count
    role_rows = conn.execute(
        """
        SELECT job_title, COUNT(*) AS cnt
        FROM lca_applications
        WHERE employer_name = ?
        GROUP BY job_title
        ORDER BY cnt DESC
        LIMIT 5
        """,
        (exact_name,),
    ).fetchall()
    top_roles = [row["job_title"] for row in role_rows if row["job_title"]]

    # Average annual wage (Year unit only)
    avg_row = conn.execute(
        """
        SELECT AVG(wage) AS avg_wage
        FROM lca_applications
        WHERE employer_name = ? AND lower(wage_unit) = 'year' AND wage IS NOT NULL
        """,
        (exact_name,),
    ).fetchone()
    avg_wage = avg_row["avg_wage"]
    avg_annual_wage = f"${avg_wage:,.0f}" if avg_wage is not None else None

    # States (sorted alphabetically)
    state_rows = conn.execute(
        """
        SELECT DISTINCT worksite_state
        FROM lca_applications
        WHERE employer_name = ? AND worksite_state IS NOT NULL
        ORDER BY worksite_state
        """,
        (exact_name,),
    ).fetchall()
    states = [row["worksite_state"] for row in state_rows]

    # approval_rate = certified / (certified + denied); excludes withdrawn
    certified = lookup["certified"]
    denied = lookup["denied"]
    denom = certified + denied
    approval_rate = f"{(certified / denom * 100):.1f}%" if denom > 0 else "N/A"

    return {
        "company": exact_name,
        "total_applications": lookup["total_applications"],
        "approval_rate": approval_rate,
        "top_roles": top_roles,
        "avg_annual_wage": avg_annual_wage,
        "avg_wage_note": "Annual wages only; hourly-rate records excluded.",
        "states_present": states,
        "certified": certified,
        "denied": denied,
        "withdrawn": lookup["withdrawn"],
    }


def query_search_sponsors(
    conn: sqlite3.Connection,
    job_title: str | None = None,
    state: str | None = None,
    city: str | None = None,
    limit: int = 10,
) -> dict:
    """Find H1B-sponsoring companies filtered by job title, state, and/or city."""
    if not any([job_title, state, city]):
        return {"error": "Please provide at least one filter: job_title, state, or city."}

    # Clamp limit
    if limit <= 0:
        limit = 10
    limit = min(limit, 50)

    filters_applied = {"job_title": job_title, "state": state, "city": city}

    # Build WHERE clause dynamically
    conditions = []
    params: list = []
    if job_title:
        conditions.append("lower(job_title) LIKE lower(?)")
        params.append(f"%{job_title}%")
    if state:
        conditions.append("upper(worksite_state) = upper(?)")
        params.append(state)
    if city:
        conditions.append("lower(worksite_city) LIKE lower(?)")
        params.append(f"%{city}%")

    where = "WHERE " + " AND ".join(conditions)

    conn.row_factory = sqlite3.Row

    # Total distinct companies matching filters (for total_count)
    count_sql = f"""
        SELECT COUNT(DISTINCT employer_name) AS total_count
        FROM lca_applications
        {where}
    """
    total_count = conn.execute(count_sql, params).fetchone()["total_count"]

    # Paginated results with per-company aggregates
    results_sql = f"""
        SELECT employer_name,
               COUNT(*) AS applications,
               SUM(CASE WHEN case_status = 'Certified' THEN 1 ELSE 0 END) AS certified,
               SUM(CASE WHEN case_status = 'Denied'    THEN 1 ELSE 0 END) AS denied
        FROM lca_applications
        {where}
        GROUP BY employer_name
        ORDER BY applications DESC
        LIMIT ?
    """
    rows = conn.execute(results_sql, params + [limit]).fetchall()

    results = []
    for row in rows:
        certified = row["certified"]
        denied = row["denied"]
        denom = certified + denied
        # approval_rate is filter-scoped (records matching the applied filters only)
        approval_rate = f"{(certified / denom * 100):.1f}%" if denom > 0 else "N/A"
        results.append({
            "company": row["employer_name"],
            "applications": row["applications"],
            "approval_rate": approval_rate,
        })

    return {
        "filters_applied": filters_applied,
        "total_count": total_count,
        "returned_count": len(results),
        "results": results,
    }
