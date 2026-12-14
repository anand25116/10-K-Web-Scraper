"""Export the gold marts as one compact JSON file for the portfolio project page.

The page only sees what the dbt marts produce, so every number on it traces back to SQL in this
repository. Tables are written as ``{"columns": [...], "rows": [...]}`` to keep the file small.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import duckdb

TABLES = {
    "companies": "select ticker, short_name, sector, sec_name, sic_description, fiscal_year_end "
                 "from stg_companies order by ticker",
    "years": "select ticker, fiscal_year, period_end, revenue, gross_profit, operating_income, net_income, "
             "operating_cash_flow, capex, free_cash_flow, research_and_development, eps_diluted, assets, "
             "liabilities, liabilities_derived, equity, cash, gross_margin, operating_margin, net_margin, "
             "fcf_margin, rnd_intensity, revenue_growth, days_to_file, revenue_concept, any_restated "
             "from mart_company_year order by ticker, fiscal_year",
    "concepts": "select metric, concept, priority, companies, company_years, tickers "
                "from mart_concept_usage order by metric, priority",
    "restatements": "select ticker, fiscal_year, metric, concept, value, first_filed, last_filed, times_reported "
                    "from fct_fundamentals where was_restated order by ticker, fiscal_year, metric",
}


def _jsonable(value):
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, float):
        return round(value, 4) if abs(value) < 1000 else round(value)
    return value


def table(con: duckdb.DuckDBPyConnection, sql: str) -> dict:
    cur = con.execute(sql)
    columns = [d[0] for d in cur.description]
    return {"columns": columns, "rows": [[_jsonable(v) for v in row] for row in cur.fetchall()]}


def test_summary(run_results: Path) -> dict:
    """Summarise the last `dbt build` from target/run_results.json."""
    if not run_results.exists():
        return {}
    results = json.loads(run_results.read_text())["results"]
    tests = [r for r in results if r["unique_id"].startswith("test.")]
    summary = {"total": len(tests)}
    for status in ("pass", "warn", "fail", "error"):
        summary[status] = sum(1 for r in tests if r["status"] == status)
    summary["results"] = sorted(
        ({"name": r["unique_id"].split(".")[2], "status": r["status"], "failures": r.get("failures")}
         for r in tests), key=lambda t: t["name"])
    return summary


def export(db_path: Path, out_path: Path, run_results: Path, state_path: Path) -> dict:
    con = duckdb.connect(db_path.as_posix(), read_only=True)
    try:
        stats = table(con, "select * from mart_pipeline_stats")
        meta = dict(zip(stats["columns"], stats["rows"][0], strict=True))
        payload = {
            "meta": {
                "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "source": "SEC EDGAR XBRL company facts (10-K and 10-K/A filings)",
                "source_url": "https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
                **meta,
                "tests": test_summary(run_results),
                "runs": json.loads(state_path.read_text()).get("runs", [])[-12:]
                if state_path.exists() else [],
            },
            **{name: table(con, sql) for name, sql in TABLES.items()},
        }
    finally:
        con.close()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")))
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=Path("data/warehouse.duckdb"))
    parser.add_argument("--out", type=Path, default=Path("site_data/sec_fundamentals.json"))
    parser.add_argument("--run-results", type=Path, default=Path("dbt/target/run_results.json"))
    parser.add_argument("--state", type=Path, default=Path("data/bronze/_state.json"))
    args = parser.parse_args()
    payload = export(args.db, args.out, args.run_results, args.state)
    size_kb = args.out.stat().st_size / 1024
    print(f"wrote {args.out} ({size_kb:.0f} KB), {payload['meta']['companies']} companies, "
          f"{payload['meta']['gold_values']} values")


if __name__ == "__main__":
    main()
