import json
import os
import sqlite3
from typing import Optional

from mcp.server.fastmcp import FastMCP
import db

DB_PATH = os.environ.get("H1B_DB_PATH", os.path.join(os.path.dirname(__file__), "h1b.db"))

mcp = FastMCP("h1b-lookup")


def get_conn() -> sqlite3.Connection:
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(
            f"Database not found at '{DB_PATH}'. "
            "Run 'python loader.py' first to build the database."
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@mcp.tool()
def lookup_company(company_name: str) -> str:
    """Check if a company sponsors H1B visas. Returns certified/denied/withdrawn counts.
    Use get_company_stats for detailed statistics."""
    conn = get_conn()
    try:
        result = db.query_lookup_company(conn, company_name)
    finally:
        conn.close()
    return json.dumps(result)


@mcp.tool()
def get_company_stats(company_name: str) -> str:
    """Get detailed H1B stats for a company: approval rate, top roles, avg wage, and states.
    Use lookup_company first if unsure of the exact company name."""
    conn = get_conn()
    try:
        result = db.query_company_stats(conn, company_name)
    finally:
        conn.close()
    return json.dumps(result)


@mcp.tool()
def search_sponsors(
    job_title: Optional[str] = None,
    state: Optional[str] = None,
    city: Optional[str] = None,
    limit: int = 10,
) -> str:
    """Find companies that sponsor H1Bs. Filter by job_title, state (2-letter), and/or city.
    At least one filter must be provided. Results sorted by application count descending."""
    conn = get_conn()
    try:
        result = db.query_search_sponsors(
            conn,
            job_title=job_title,
            state=state,
            city=city,
            limit=limit,
        )
    finally:
        conn.close()
    return json.dumps(result)


if __name__ == "__main__":
    mcp.run()
