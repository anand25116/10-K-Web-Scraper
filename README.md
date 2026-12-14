# SEC 10-K fundamentals pipeline

Turns the raw XBRL facts that public companies file with the SEC into a clean, tested table of
annual fundamentals (revenue, margins, cash flow, balance sheet) for 38 large US companies, and
publishes it to an interactive page on my portfolio:
**[anand25116.github.io/projects/sec-fundamentals](https://anand25116.github.io/projects/sec-fundamentals/)**

It started as a script that scraped the EDGAR filing index with BeautifulSoup. It is now an
incremental-style medallion pipeline built on the SEC's structured APIs, DuckDB and dbt, with
tests at every layer and a weekly refresh in GitHub Actions.

## Architecture

```mermaid
flowchart LR
    A[SEC EDGAR APIs<br/>company tickers, company facts,<br/>submissions] -->|ingest.py<br/>rate limited, retries| B[(Bronze<br/>parquet, one folder per run<br/>one row per XBRL fact)]
    B -->|stg_facts, stg_companies| C[(Silver<br/>10-K facts, typed,<br/>latest snapshot per company)]
    C -->|int_annual_facts| D[(Annual values<br/>periods resolved,<br/>restatements tracked)]
    D -->|concept_map seed| E[(Gold<br/>fct_fundamentals<br/>mart_company_year<br/>mart_concept_usage)]
    E -->|export.py| F[site_data/<br/>sec_fundamentals.json]
    F --> G[Portfolio page]
```

## Why raw XBRL is hard, and what the pipeline does about it

| Problem in the source | How it is handled |
|---|---|
| A 10-K reports this year **plus** prior-year comparatives and sometimes quarters, and the SEC's `fy`/`fp` fields describe the filing, not the period. | Keep only 350-380 day durations and derive the fiscal year from the period end date (`int_annual_facts`). |
| The same period is reported again in later filings, sometimes **restated**. | Keep the latest filed value, and record first filed date, times reported and whether the number changed. |
| Companies use **different tags** for the same idea (revenue alone has 5 common ones) and switch tags over time (ASC 606 in 2018). | `seeds/concept_map.csv` maps tags to metrics with a priority; the highest-priority tag a company actually reported wins, and the tag used is kept for lineage. |
| Balance sheet values appear for many dates. | Instant facts are kept only at annual period ends. |
| Many companies never tag total liabilities. | Derived from `LiabilitiesAndStockholdersEquity - StockholdersEquity`, and flagged. |
| Fiscal years end in different months (Apple Sept, Microsoft June, Walmart Jan). | Labelled by the calendar year they mostly cover, so a year ending Jan-Mar counts as the prior year. |

## Data tests

`dbt build` runs every model and then every test; the refresh fails if any error-level test fails.

* **Generic:** not null, accepted values (metrics, sectors), `positive` revenue and assets,
  `between` bounds on margins (warn) and days-to-file.
* **Singular:** one row per company and year; **assets = liabilities + equity** within 0.1%;
  every company has revenue in at least 3 years (catches an unmapped revenue tag); gold is not empty.
* **Python (`pytest`):** a fake EDGAR built in code (`tests/conftest.py`) covers comparatives,
  quarterly facts inside a 10-K, a restatement, a January year end, a tag switch and a missing
  ticker, then runs ingest, `dbt build` and the export end to end.

## Run it

```bash
make install
export SEC_USER_AGENT="Your Name you@example.com"   # SEC requires a name and contact email
make all        # ingest -> dbt build -> export
make test lint
```

Companies are listed in `dbt/seeds/companies.csv`. Banks and insurers are left out on purpose:
their statements don't have revenue or gross profit in the same sense.

## Layout

```
src/sec_fundamentals/ingest.py   EDGAR client and bronze writer
src/sec_fundamentals/export.py   gold marts -> compact JSON for the page
dbt/models/staging               typed 10-K facts, company profiles
dbt/models/intermediate          annual periods and restatements
dbt/models/marts                 fct_fundamentals, mart_company_year, mart_concept_usage, mart_pipeline_stats
dbt/seeds                        companies, XBRL concept map
dbt/tests, dbt/macros            singular and custom generic tests
.github/workflows                ci (lint + tests), refresh (weekly real-data run)
```

Source: [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).
SEC data is public; requests stay under the SEC's 10 per second limit.
