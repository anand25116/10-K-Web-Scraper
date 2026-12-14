"""Ingest XBRL company facts and filing metadata from SEC EDGAR into a bronze parquet layer.

Sources (SEC EDGAR APIs, no key needed, but SEC requires a User-Agent naming you and an email):
  * https://www.sec.gov/files/company_tickers.json           ticker -> CIK
  * https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json   every XBRL fact a company filed
  * https://data.sec.gov/submissions/CIK##########.json      company profile (SIC, fiscal year end)

Company facts are deeply nested ({taxonomy: {concept: {units: {unit: [fact, ...]}}}}) and concept
names are JSON keys, which is awkward in SQL. This step flattens them into one row per fact and
keeps every field as the SEC returned it. Nothing is filtered or cleaned here: that is dbt's job.

Each run writes to its own folder (bronze/run=<id>/), so a run can be replayed and staging can
pick the latest snapshot per company.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import logging
import os
import time
import uuid
from pathlib import Path

import duckdb
import requests

log = logging.getLogger("ingest")

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
TAXONOMIES = ("us-gaap", "dei")
FACT_FIELDS = ("start", "end", "val", "accn", "fy", "fp", "form", "filed", "frame")


class Client:
    """A polite EDGAR client: identifies itself, stays under SEC's 10 requests/second, retries."""

    def __init__(self, user_agent: str, session: requests.Session | None = None,
                 min_interval: float = 0.15, retries: int = 5, backoff: float = 2.0):
        if not user_agent or "@" not in user_agent:
            raise ValueError("SEC requires a User-Agent with a name and an email, e.g. 'Jane Doe jane@example.com'. "
                             "Set SEC_USER_AGENT.")
        self.session = session or requests.Session()
        self.headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
        self.min_interval, self.retries, self.backoff = min_interval, retries, backoff
        self._last = 0.0

    def get_json(self, url: str) -> dict:
        for attempt in range(1, self.retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                resp = self.session.get(url, headers=self.headers, timeout=60)
                if resp.status_code == 404:
                    raise FileNotFoundError(url)
                if resp.status_code in (403, 429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                return resp.json()
            except requests.RequestException as exc:
                if attempt == self.retries:
                    raise
                pause = self.backoff ** attempt
                log.warning("%s failed (%s), retrying in %ss", url, exc, pause)
                time.sleep(pause)
        raise AssertionError("unreachable")


def read_companies(path: Path) -> list[dict]:
    with path.open() as fh:
        return list(csv.DictReader(fh))


def flatten_facts(payload: dict) -> list[dict]:
    """One row per fact. Keeps the SEC's own fields; adds taxonomy, concept, label and unit."""
    rows = []
    cik = payload.get("cik")
    for taxonomy in TAXONOMIES:
        for concept, body in payload.get("facts", {}).get(taxonomy, {}).items():
            for unit, facts in body.get("units", {}).items():
                for fact in facts:
                    row = {"cik": cik, "entity_name": payload.get("entityName"), "taxonomy": taxonomy,
                           "concept": concept, "label": body.get("label"), "unit": unit}
                    row.update({f: fact.get(f) for f in FACT_FIELDS})
                    rows.append(row)
    return rows


def write_parquet(rows: list[dict], path: Path, run_id: str, ingested_at: str) -> int:
    if not rows:
        return 0
    tmp = path.with_suffix(".jsonl")
    with tmp.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    con = duckdb.connect()
    try:
        con.execute(
            "copy (select *, ?::varchar as _run_id, ?::timestamp as _ingested_at "
            "from read_json(?, format='newline_delimited', columns={"
            "cik:'BIGINT', entity_name:'VARCHAR', taxonomy:'VARCHAR', concept:'VARCHAR', label:'VARCHAR', "
            "unit:'VARCHAR', start:'VARCHAR', \"end\":'VARCHAR', val:'DOUBLE', accn:'VARCHAR', fy:'VARCHAR', "
            "fp:'VARCHAR', form:'VARCHAR', filed:'VARCHAR', frame:'VARCHAR'})) "
            f"to '{path.as_posix()}' (format parquet)",
            [run_id, ingested_at, tmp.as_posix()],
        )
    finally:
        con.close()
        tmp.unlink(missing_ok=True)
    return len(rows)


def profile_row(ticker: str, submissions: dict) -> dict:
    return {
        "ticker": ticker,
        "cik": int(submissions.get("cik")),
        "name": submissions.get("name"),
        "sic": submissions.get("sic"),
        "sic_description": submissions.get("sicDescription"),
        "fiscal_year_end": submissions.get("fiscalYearEnd"),
        "exchanges": ",".join(submissions.get("exchanges") or []),
        "category": submissions.get("category"),
    }


def run(bronze_dir: Path, companies_csv: Path, client: Client) -> dict:
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:6]
    ingested_at = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat(timespec="microseconds")
    run_dir = bronze_dir / f"run={run_id}"
    (run_dir / "facts").mkdir(parents=True)

    tickers = {v["ticker"].upper(): int(v["cik_str"]) for v in client.get_json(TICKERS_URL).values()}
    profiles, summary, missing = [], [], []
    for company in read_companies(companies_csv):
        ticker = company["ticker"].upper()
        cik = tickers.get(ticker)
        if cik is None:
            log.warning("%s is not in SEC's ticker list, skipping", ticker)
            missing.append(ticker)
            continue
        try:
            facts = client.get_json(FACTS_URL.format(cik=cik))
        except FileNotFoundError:
            log.warning("%s (CIK %s) has no XBRL company facts, skipping", ticker, cik)
            missing.append(ticker)
            continue
        profiles.append(profile_row(ticker, client.get_json(SUBMISSIONS_URL.format(cik=cik))))
        n = write_parquet(flatten_facts(facts), run_dir / "facts" / f"cik={cik:010d}.parquet", run_id, ingested_at)
        summary.append({"ticker": ticker, "cik": cik, "facts": n})
        log.info("%s: %s facts", ticker, n)

    if not profiles:
        raise RuntimeError("No company could be ingested; check SEC_USER_AGENT and the ticker list.")
    con = duckdb.connect()
    try:
        prof = run_dir / "profiles.jsonl"
        prof.write_text("".join(json.dumps(p) + "\n" for p in profiles))
        con.execute(f"copy (select *, '{run_id}' as _run_id from read_json('{prof.as_posix()}', "
                    "format='newline_delimited')) "
                    f"to '{(run_dir / 'profiles.parquet').as_posix()}' (format parquet)")
        prof.unlink()
    finally:
        con.close()

    state_path = bronze_dir / "_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"runs": []}
    state["runs"].append({"run_id": run_id, "ingested_at": ingested_at, "companies": len(summary),
                          "facts": sum(s["facts"] for s in summary), "missing": missing})
    state["runs"] = state["runs"][-50:]
    state_path.write_text(json.dumps(state, indent=2) + "\n")
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bronze-dir", type=Path, default=Path("data/bronze"))
    parser.add_argument("--companies", type=Path, default=Path("dbt/seeds/companies.csv"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(args.bronze_dir, args.companies, Client(os.getenv("SEC_USER_AGENT", "")))


if __name__ == "__main__":
    main()
