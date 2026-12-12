-- One row per day from the first to the last voucher date. Fiscal year runs April to March, named by its starting year (FY2025 = Apr 2025 to Mar 2026).
with days as (

    select cast(unnest(generate_series(min(voucher_date), max(voucher_date), interval 1 day)) as date) as date_day
    from {{ ref('stg_focus__voucher_lines') }}

)

select
    date_day,
    year(date_day - interval 3 month) as fiscal_year,
    quarter(date_day - interval 3 month) as fiscal_quarter,
    month(date_day - interval 3 month) as fiscal_month_no,
    year(date_day) as calendar_year,
    cast(date_trunc('month', date_day) as date) as month_start,
    monthname(date_day) as month_name,
    cast(date_trunc('week', date_day) as date) as week_start,
    dayname(date_day) as day_of_week,
    isodow(date_day) in (6, 7) as is_weekend
from days
