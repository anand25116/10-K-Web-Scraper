-- Which XBRL tag each company used for each metric, and how often. This is the mapping work
-- that turns raw filings into comparable numbers.
select
    metric,
    concept,
    min(concept_priority)                       as priority,
    count(distinct ticker)                      as companies,
    count(*)                                    as company_years,
    string_agg(distinct ticker, ',' order by ticker) as tickers
from {{ ref('fct_fundamentals') }}
group by metric, concept
