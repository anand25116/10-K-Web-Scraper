select 'fct_fundamentals is empty' as problem
where not exists (select 1 from {{ ref('fct_fundamentals') }})
