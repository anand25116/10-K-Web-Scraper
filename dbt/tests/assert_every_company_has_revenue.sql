-- Every tracked company must end up with revenue in at least 3 fiscal years. If one doesn't,
-- it uses a revenue tag that isn't in seeds/concept_map.csv yet.
select c.ticker, count(m.revenue) as years_with_revenue
from {{ ref('stg_companies') }} c
left join {{ ref('mart_company_year') }} m using (ticker)
group by c.ticker
having count(m.revenue) < 3
