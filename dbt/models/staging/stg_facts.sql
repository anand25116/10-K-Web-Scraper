-- Silver: every us-gaap fact from annual reports (10-K and amendments), typed.
-- Bronze keeps one snapshot per run; company facts are a full history each time, so we only
-- read each company's latest run.

with facts as (
    select * from read_parquet('{{ var("bronze_dir") }}/run=*/facts/*.parquet', union_by_name = true)
),

latest as (
    select cik, max(_run_id) as _run_id from facts group by cik
)

select
    f.cik,
    f.concept,
    f.unit,
    try_cast(f.start as date)                             as period_start,
    cast(f."end" as date)                                 as period_end,
    f.val                                                 as value,
    f.accn,
    f.form,
    cast(f.filed as date)                                 as filed,
    f.frame,
    case when f.start is null then 'instant' else 'duration' end as period_type,
    date_diff('day', try_cast(f.start as date), cast(f."end" as date)) as duration_days
from facts f
join latest using (cik, _run_id)
where f.taxonomy = 'us-gaap'
  and f.form in ('10-K', '10-K/A')
  and f.val is not null
