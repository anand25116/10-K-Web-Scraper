-- Annual values for the concepts we care about, one row per company, concept and period.
--
-- Three things make raw XBRL tricky, and each is handled here:
--   1. A 10-K reports several periods (this year plus comparatives, sometimes quarters), and the
--      SEC's fy/fp fields describe the *filing*, not the period. So we keep only ~1-year durations
--      and derive the fiscal year from the period end date (see fiscal_year below).
--   2. The same period is reported again in later filings, sometimes restated. We keep the most
--      recently filed value, and remember when it was first filed and whether it ever changed.
--   3. Balance-sheet (instant) facts appear for many dates. We keep only dates that are the end
--      of an annual period for that company.

with mapped as (
    select f.*, m.metric, m.priority
    from {{ ref('stg_facts') }} f
    join {{ ref('concept_map') }} m
      on m.concept = f.concept and m.unit = f.unit and m.period_type = f.period_type
),

annual_ends as (
    select distinct cik, period_end
    from {{ ref('stg_facts') }}
    where period_type = 'duration' and duration_days between 350 and 380
),

annual as (
    select mapped.*
    from mapped
    left join annual_ends a using (cik, period_end)
    where (period_type = 'duration' and duration_days between 350 and 380)
       or (period_type = 'instant' and a.cik is not null)
),

versions as (
    select
        *,
        min(filed) over w                          as first_filed,
        count(distinct value) over w               as distinct_values,
        count(*) over w                            as times_reported
    from annual
    window w as (partition by cik, concept, unit, period_type, period_start, period_end)
)

select
    cik,
    metric,
    concept,
    priority,
    unit,
    period_type,
    period_start,
    period_end,
    -- Fiscal years are labelled by the calendar year they mostly cover, so companies line up on
    -- one axis: a year ending in Jan-Mar (retailers, 52/53-week years ending in early January)
    -- belongs to the prior calendar year. Years ending Apr-Dec keep their own year.
    year(period_end - interval 3 month)            as fiscal_year,
    value,
    accn,
    filed                                          as last_filed,
    first_filed,
    times_reported,
    distinct_values > 1                            as was_restated
from versions
qualify row_number() over (
    partition by cik, concept, unit, period_type, period_start, period_end
    order by filed desc, accn desc
) = 1
