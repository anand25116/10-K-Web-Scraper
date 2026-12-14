"""A fake EDGAR built in code, small enough to reason about and covering the awkward cases:

* AAPL: every 10-K repeats two prior years (comparatives) and quarterly facts; FY2019 revenue
  is restated in a later filing; it never tags total Liabilities (we derive it).
* WMT: fiscal years end in late January (FY2023 ends 2024-01-31); it switches revenue tag from
  SalesRevenueNet to RevenueFromContractWithCustomerExcludingAssessedTax, and in the overlap
  year reports both.
* NKE: not in the ticker list, so ingest must skip it and record it as missing.
"""

import datetime as dt

import pytest

CIKS = {"AAPL": 320193, "WMT": 104169}


def _fact(start, end, val, fy, filed, form="10-K", accn=None):
    f = {"end": end.isoformat(), "val": val, "accn": accn or f"0000-{filed.isoformat()}", "fy": fy,
         "fp": "FY", "form": form, "filed": filed.isoformat()}
    if start is not None:
        f["start"] = start.isoformat()
    return f


def build_facts(ticker: str) -> dict:
    facts: dict[str, dict] = {}

    def add(concept, unit, fact):
        facts.setdefault(concept, {"label": concept, "units": {}})["units"].setdefault(unit, []).append(fact)

    if ticker == "AAPL":
        for filing_year in range(2016, 2025):          # 10-K for FY(filing_year-1), filed in Nov
            filed = dt.date(filing_year - 1, 11, 1)
            for fy in (filing_year - 3, filing_year - 2, filing_year - 1):
                start, end = dt.date(fy - 1, 9, 28), dt.date(fy, 9, 27)
                revenue = 100.0 + 10 * (fy - 2013)
                if fy == 2019 and filing_year - 1 >= 2020:
                    revenue += 5                        # restated in the FY2020 report onwards
                add("Revenues", "USD", _fact(start, end, revenue, filing_year - 1, filed))
                add("GrossProfit", "USD", _fact(start, end, revenue * 0.4, filing_year - 1, filed))
                add("OperatingIncomeLoss", "USD", _fact(start, end, revenue * 0.25, filing_year - 1, filed))
                add("NetIncomeLoss", "USD", _fact(start, end, revenue * 0.2, filing_year - 1, filed))
                add("NetCashProvidedByUsedInOperatingActivities", "USD",
                    _fact(start, end, revenue * 0.3, filing_year - 1, filed))
                add("PaymentsToAcquirePropertyPlantAndEquipment", "USD",
                    _fact(start, end, revenue * 0.05, filing_year - 1, filed))
                add("EarningsPerShareDiluted", "USD/shares", _fact(start, end, 1.5, filing_year - 1, filed))
                # a quarter inside the 10-K: must not be mistaken for a year
                add("Revenues", "USD", _fact(end - dt.timedelta(days=90), end, revenue / 3, filing_year - 1, filed))
                # balance sheet at year end, plus an off-cycle date that must be ignored
                assets = 500.0 + fy
                add("Assets", "USD", _fact(None, end, assets, filing_year - 1, filed))
                add("LiabilitiesAndStockholdersEquity", "USD", _fact(None, end, assets, filing_year - 1, filed))
                add("StockholdersEquity", "USD", _fact(None, end, assets * 0.3, filing_year - 1, filed))
                add("Assets", "USD", _fact(None, end - dt.timedelta(days=91), 1.0, filing_year - 1, filed))
        # a 10-Q fact must never reach silver
        add("Revenues", "USD", _fact(dt.date(2023, 9, 30), dt.date(2023, 12, 30), 999.0, 2024,
                                      dt.date(2024, 2, 1), form="10-Q"))
    elif ticker == "WMT":
        for fy in range(2016, 2024):
            start, end = dt.date(fy, 2, 1), dt.date(fy + 1, 1, 31)
            filed = dt.date(fy + 1, 3, 20)
            revenue = 400.0 + 20 * (fy - 2016)
            if fy <= 2018:
                add("SalesRevenueNet", "USD", _fact(start, end, revenue, fy + 1, filed))
            if fy >= 2018:                              # 2018 reports both tags
                add("RevenueFromContractWithCustomerExcludingAssessedTax", "USD",
                    _fact(start, end, revenue, fy + 1, filed))
            add("OperatingIncomeLoss", "USD", _fact(start, end, revenue * 0.05, fy + 1, filed))
            add("ProfitLoss", "USD", _fact(start, end, revenue * 0.03, fy + 1, filed))
            assets = 2000.0 + fy
            add("Assets", "USD", _fact(None, end, assets, fy + 1, filed))
            add("Liabilities", "USD", _fact(None, end, assets * 0.6, fy + 1, filed))
            add("StockholdersEquity", "USD", _fact(None, end, assets * 0.4, fy + 1, filed))
            add("LiabilitiesAndStockholdersEquity", "USD", _fact(None, end, assets, fy + 1, filed))
    return {"cik": CIKS[ticker], "entityName": ticker + " Inc.",
            "facts": {"us-gaap": facts, "dei": {"EntityCommonStockSharesOutstanding": {
                "label": "Shares", "units": {"shares": [_fact(None, dt.date(2023, 1, 1), 10.0, 2023,
                                                               dt.date(2023, 2, 1))]}}}}}


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append((url, headers))
        if url.endswith("company_tickers.json"):
            return FakeResponse({str(i): {"cik_str": cik, "ticker": t, "title": t}
                                 for i, (t, cik) in enumerate(CIKS.items())})
        cik = int(url.rsplit("CIK", 1)[1].split(".")[0])
        ticker = next(t for t, c in CIKS.items() if c == cik)
        if "/companyfacts/" in url:
            return FakeResponse(build_facts(ticker))
        if "/submissions/" in url:
            fye = "0131" if ticker == "WMT" else "0927"
            return FakeResponse({"cik": str(cik), "name": ticker + " Inc.", "sic": "3571",
                                 "sicDescription": "Test", "fiscalYearEnd": fye, "exchanges": ["Nasdaq"],
                                 "category": "Large accelerated filer"})
        return FakeResponse({}, 404)


@pytest.fixture
def fake_session():
    return FakeSession()
