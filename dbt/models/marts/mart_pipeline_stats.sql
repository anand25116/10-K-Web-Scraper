-- Row counts from raw to gold, for the project page.
with bronze as (
    select count(*) as facts_in_bronze, count(distinct cik) as companies_in_bronze,
           count(distinct concept) as concepts_in_bronze, count(distinct _run_id) as ingest_runs,
           max(_ingested_at) as last_ingested_at
    from read_parquet('{{ var("bronze_dir") }}/run=*/facts/*.parquet', union_by_name = true)
),
silver as (select count(*) as facts_in_annual_reports from {{ ref('stg_facts') }}),
inter as (
    select count(*) as annual_values, count_if(was_restated) as restated_values,
           sum(times_reported) as times_reported
    from {{ ref('int_annual_facts') }}
),
gold as (
    select count(*) as gold_values, count(distinct ticker) as companies,
           min(fiscal_year) as first_fiscal_year, max(fiscal_year) as last_fiscal_year
    from {{ ref('fct_fundamentals') }}
),
derived as (
    select count_if(liabilities_derived) as liabilities_derived_rows, count(*) as company_years
    from {{ ref('mart_company_year') }}
)
select * from bronze, silver, inter, gold, derived
