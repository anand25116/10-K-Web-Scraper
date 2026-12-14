-- One row per company and fiscal year, with the ratios analysts actually look at.
with wide as (
    select
        ticker, short_name, sector, fiscal_year,
        max(period_end)                                                    as period_end,
        max(value) filter (where metric = 'revenue')                       as revenue,
        max(value) filter (where metric = 'gross_profit')                  as gross_profit,
        max(value) filter (where metric = 'operating_income')              as operating_income,
        max(value) filter (where metric = 'net_income')                    as net_income,
        max(value) filter (where metric = 'operating_cash_flow')           as operating_cash_flow,
        max(value) filter (where metric = 'capex')                         as capex,
        max(value) filter (where metric = 'research_and_development')      as research_and_development,
        max(value) filter (where metric = 'eps_diluted')                   as eps_diluted,
        max(value) filter (where metric = 'assets')                        as assets,
        max(value) filter (where metric = 'liabilities')                   as liabilities_reported,
        max(value) filter (where metric = 'equity')                        as equity,
        max(value) filter (where metric = 'liabilities_and_equity')        as liabilities_and_equity,
        max(value) filter (where metric = 'cash')                          as cash,
        max(first_filed) filter (where metric = 'revenue')                 as revenue_first_filed,
        max(concept) filter (where metric = 'revenue')                     as revenue_concept,
        bool_or(was_restated)                                              as any_restated
    from {{ ref('fct_fundamentals') }}
    group by all
)

select
    *,
    -- Many companies never tag total liabilities; derive it from the balance sheet identity.
    coalesce(liabilities_reported, liabilities_and_equity - equity)          as liabilities,
    liabilities_reported is null and liabilities_and_equity is not null      as liabilities_derived,
    gross_profit / nullif(revenue, 0)                                        as gross_margin,
    operating_income / nullif(revenue, 0)                                    as operating_margin,
    net_income / nullif(revenue, 0)                                          as net_margin,
    operating_cash_flow - capex                                              as free_cash_flow,
    (operating_cash_flow - capex) / nullif(revenue, 0)                       as fcf_margin,
    research_and_development / nullif(revenue, 0)                            as rnd_intensity,
    revenue / nullif(lag(revenue) over (partition by ticker order by fiscal_year), 0) - 1 as revenue_growth,
    date_diff('day', period_end, revenue_first_filed)                        as days_to_file
from wide
