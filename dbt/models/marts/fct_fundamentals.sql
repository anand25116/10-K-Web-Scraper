-- Gold: one value per company, fiscal year and metric, with the XBRL concept it came from.
-- Companies tag the same idea differently (revenue alone has five common tags), so for each
-- metric we take the highest-priority concept the company actually reported that year.
select
    c.ticker,
    c.short_name,
    c.sector,
    f.fiscal_year,
    f.period_end,
    f.metric,
    f.value,
    f.concept,
    f.priority                                     as concept_priority,
    f.first_filed,
    f.last_filed,
    f.times_reported,
    f.was_restated
from {{ ref('int_annual_facts') }} f
join {{ ref('stg_companies') }} c using (cik)
where f.fiscal_year between {{ var('first_fiscal_year') }} and year(current_date)
qualify row_number() over (
    partition by c.ticker, f.fiscal_year, f.metric
    order by f.priority, f.period_end desc
) = 1
