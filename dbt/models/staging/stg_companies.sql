-- One row per tracked company: our sector label (seed) plus SEC's profile from the latest run.
with profiles as (
    select * from read_parquet('{{ var("bronze_dir") }}/run=*/profiles.parquet', union_by_name = true)
    qualify row_number() over (partition by ticker order by _run_id desc) = 1
)
select
    s.ticker,
    s.short_name,
    s.sector,
    p.cik,
    p.name               as sec_name,
    p.sic,
    p.sic_description,
    p.fiscal_year_end
from {{ ref('companies') }} s
join profiles p on p.ticker = s.ticker
