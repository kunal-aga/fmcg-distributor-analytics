-- One row per line of any voucher (Focus data), latest load of each database.
with source as (

    select * from {{ source('focus', 'data') }}
    qualify load_time = max(load_time) over (partition by database)

),

dated as (

    select
        *,
        {{ focus_to_date('Date_') }} as focus_voucher_date,
        -- Opening balances (256) and opening stock (512) keep the original bill dates, which can be years earlier.
        VoucherType in (256, 512) as is_opening_voucher
    from source

),

-- Each database holds one fiscal year (April to March, named by its starting year): the year most of its other vouchers fall in.
fiscal as (

    select
        *,
        year(focus_voucher_date - interval 3 month) as focus_fiscal_year,
        mode(case when not is_opening_voucher then year(focus_voucher_date - interval 3 month) end)
            over (partition by database) as fiscal_year
    from dated

),

-- A few dates have a mistyped year (three Focus5078 invoices read 2156-09-09 for 2026-09-09).
-- A non-opening date outside its database's fiscal year keeps month and day and moves into that year.
corrected as (

    select
        *,
        not is_opening_voucher and focus_fiscal_year <> fiscal_year as is_voucher_date_corrected,
        case when not is_opening_voucher and focus_fiscal_year <> fiscal_year
            then to_years(cast(fiscal_year - focus_fiscal_year as integer))
            else interval 0 day
        end as date_shift
    from fiscal

)

select
    database as source_database,
    fiscal_year,
    BodyId as line_id,
    HeaderOff as header_id,
    nullif(SalesOff, 0) as item_line_id,
    VoucherType as voucher_type_id,
    trim(VoucherNo) as voucher_no,
    cast(focus_voucher_date + date_shift as date) as voucher_date,
    is_voucher_date_corrected,
    focus_voucher_date,
    -- For sales and purchases: account_id is the SALES/PURCHASES ledger, contra_account_id the customer or supplier.
    nullif(Code, 0) as account_id,
    nullif(BookNo, 0) as contra_account_id,
    Amount1 as account_amount,
    Amount2 as contra_amount,
    nullif(ProductCode, 0) as product_id,
    cast({{ focus_to_date('DueDate') }} + date_shift as date) as due_date,
    nullif(BillWiseOff, 0) as bill_ref_id,
    Flags & 1024 = 1024 as is_balance_posting,
    Flags & 512 = 512 as is_stock_posting,
    load_time
from corrected
