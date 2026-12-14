"""End to end: fake EDGAR -> bronze parquet -> dbt build (models + tests) -> JSON export."""

import json
import os
import subprocess
from pathlib import Path

import duckdb
import pytest

from sec_fundamentals import export, ingest
from tests.conftest import FakeSession

DBT_DIR = Path(__file__).parents[1] / "dbt"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("pipeline")
    bronze, db = root / "bronze", root / "warehouse.duckdb"
    companies = root / "companies.csv"
    companies.write_text("ticker,cik,short_name,sector\nAAPL,320193,Apple,Technology\nWMT,104169,Walmart,Consumer\n")
    for _ in range(2):  # two runs: staging must read only the latest snapshot per company
        ingest.run(bronze, companies, ingest.Client("Test test@example.com", session=FakeSession(), min_interval=0))

    target = root / "target"
    env = {**os.environ, "SEC_DUCKDB_PATH": db.as_posix(), "DBT_TARGET_PATH": target.as_posix()}
    result = subprocess.run(
        ["dbt", "build", "--profiles-dir", ".", "--vars", json.dumps({"bronze_dir": bronze.as_posix()})],
        cwd=DBT_DIR, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout[-5000:]
    out = root / "site.json"
    payload = export.export(db, out, target / "run_results.json", bronze / "_state.json")
    return {"db": db, "payload": payload}


def q(built, sql, params=None):
    con = duckdb.connect(built["db"].as_posix(), read_only=True)
    try:
        return con.execute(sql, params or []).fetchall()
    finally:
        con.close()


def test_one_value_per_year_despite_comparatives_and_quarters(built):
    rows = q(built, "select fiscal_year, revenue from mart_company_year where ticker='AAPL' order by 1")
    assert [r[0] for r in rows] == list(range(2015, 2024))
    assert dict(rows)[2020] == 170.0          # the annual figure, not the quarter or the 10-Q


def test_restatement_keeps_latest_value_and_flags_it(built):
    value, restated, first, last = q(built, "select value, was_restated, first_filed, last_filed "
                                            "from fct_fundamentals where ticker='AAPL' and fiscal_year=2019 "
                                            "and metric='revenue'")[0]
    assert value == 165.0 and restated is True and first < last


def test_january_year_end_belongs_to_prior_fiscal_year(built):
    years = [r[0] for r in q(built, "select fiscal_year from mart_company_year where ticker='WMT' order by 1")]
    assert years == list(range(2016, 2024))


def test_concept_priority_and_mapping(built):
    rows = dict(q(built, "select fiscal_year, revenue_concept from mart_company_year where ticker='WMT'"))
    assert rows[2017] == "SalesRevenueNet"
    assert rows[2018] == "RevenueFromContractWithCustomerExcludingAssessedTax"  # priority 2 beats 3
    assert q(built, "select max(value) from fct_fundamentals where ticker='WMT' and metric='net_income'")[0][0] > 0


def test_balance_sheet_only_uses_year_end_and_derives_liabilities(built):
    assets, liabilities, derived = q(built, "select assets, liabilities, liabilities_derived "
                                            "from mart_company_year where ticker='AAPL' and fiscal_year=2020")[0]
    assert assets == 2520.0
    assert derived is True and liabilities == pytest.approx(2520.0 * 0.7)


def test_ratios(built):
    gm, growth, fcf_margin, days = q(built, "select gross_margin, revenue_growth, fcf_margin, days_to_file "
                                            "from mart_company_year where ticker='AAPL' and fiscal_year=2021")[0]
    assert gm == pytest.approx(0.4) and fcf_margin == pytest.approx(0.25)
    assert growth == pytest.approx(180 / 170 - 1)
    assert days == 35


def test_export_payload(built):
    p = built["payload"]
    meta = p["meta"]
    assert meta["companies"] == 2 and meta["ingest_runs"] == 2
    assert meta["tests"]["fail"] == 0 and meta["tests"]["error"] == 0 and meta["tests"]["total"] >= 12
    assert meta["restated_values"] >= 1
    for key in ("companies", "years", "concepts", "restatements"):
        assert p[key]["rows"], key
    revenue_tags = {r[1] for r in p["concepts"]["rows"] if r[0] == "revenue"}
    assert revenue_tags == {"Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax"}
