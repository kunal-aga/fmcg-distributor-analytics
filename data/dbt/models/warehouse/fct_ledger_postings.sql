-- One row per account per balance posting: each Focus line posts Amount1 to its account and Amount2 to its contra account (positive = credit).
with lines as (

    select l.*
    from {{ ref('stg_focus__voucher_lines') }} as l
    inner join {{ ref('stg_focus__voucher_headers') }} as h
        on l.source_database = h.source_database and l.header_id = h.header_id
    where l.is_balance_posting
        and not h.is_deleted
        and not h.is_post_dated_pending

),

sides as (

    select *, 1 as side, account_id as posted_account_id, contra_account_id as other_account_id, account_amount as amount from lines
    union all
    select *, 2 as side, contra_account_id, account_id, contra_amount from lines

)

select
    source_database || '-' || line_id || '-' || side as posting_key,
    source_database,
    fiscal_year,
    line_id,
    header_id,
    voucher_type_id,
    voucher_no,
    voucher_date as posting_date,
    posted_account_id as account_id,
    other_account_id,
    greatest(-amount, 0) as debit_amount,
    greatest(amount, 0) as credit_amount,
    due_date,
    bill_ref_id
from sides
where amount <> 0
