-- Assets must equal liabilities plus equity. A gap means we picked the wrong period or tag.
select ticker, fiscal_year, assets, liabilities_and_equity
from {{ ref('mart_company_year') }}
where assets is not null and liabilities_and_equity is not null
  and abs(assets - liabilities_and_equity) > 0.001 * assets
