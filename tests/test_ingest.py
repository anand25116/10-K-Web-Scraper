import pytest

from sec_fundamentals import ingest
from tests.conftest import FakeSession, build_facts


def test_user_agent_must_identify_you():
    with pytest.raises(ValueError):
        ingest.Client("python-requests")


def test_flatten_keeps_every_fact_with_its_concept():
    rows = ingest.flatten_facts(build_facts("WMT"))
    assert {r["taxonomy"] for r in rows} == {"us-gaap", "dei"}
    rev = [r for r in rows if r["concept"] == "SalesRevenueNet"]
    assert len(rev) == 3 and all(r["unit"] == "USD" and r["start"] for r in rev)
    assert all(r["start"] is None for r in rows if r["concept"] == "Assets")


def test_run_writes_bronze_and_records_missing(tmp_path):
    companies = tmp_path / "companies.csv"
    companies.write_text("ticker,cik,short_name,sector\nAAPL,320193,Apple,Technology\nWMT,104169,Walmart,Consumer\n"
                         "NKE,320187,Nike,Consumer\n")
    session = FakeSession()
    client = ingest.Client("Test Person test@example.com", session=session, min_interval=0)
    state = ingest.run(tmp_path / "bronze", companies, client)
    run = state["runs"][-1]
    assert run["companies"] == 2 and run["missing"] == ["NKE"] and run["facts"] > 100
    assert all(h["User-Agent"] == "Test Person test@example.com" for _, h in session.calls)
    files = sorted(p.name for p in (tmp_path / "bronze").glob("run=*/facts/*.parquet"))
    assert files == ["cik=0000104169.parquet", "cik=0000320193.parquet"]
