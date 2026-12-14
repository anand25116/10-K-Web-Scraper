select ticker, fiscal_year, count(*) as n
from {{ ref('mart_company_year') }}
group by 1, 2
having count(*) > 1
