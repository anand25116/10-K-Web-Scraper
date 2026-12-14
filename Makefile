.PHONY: install ingest build export all test lint clean

DBT = cd dbt && dbt

install:
	pip install -e ".[dev]"

ingest:            ## pull XBRL company facts for every company in dbt/seeds/companies.csv
	python -m sec_fundamentals.ingest

build:             ## dbt: seeds -> staging -> marts, then run every data test
	$(DBT) build --profiles-dir .

export:            ## write site_data/sec_fundamentals.json for the portfolio page
	python -m sec_fundamentals.export

all: ingest build export

test:
	pytest -q

lint:
	ruff check src tests

clean:
	rm -rf data dbt/target dbt/logs
