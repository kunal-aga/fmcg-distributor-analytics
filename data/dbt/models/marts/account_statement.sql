-- One row per posting, all databases, with the running balance within each database (debit - credit, starting from its opening balance).
-- fiscal_year is the database's year: opening postings carry the original bill date, which can fall in an earlier year.
-- Amounts are rounded before the running balance, so it always matches the debits and credits shown.
with postings as (

    select
        * replace (
            cast(debit_amount as decimal(18, 2)) as debit_amount,
            cast(credit_amount as decimal(18, 2)) as credit_amount
        )
    from {{ ref('fct_ledger_postings') }}

)

select
    p.source_database,
    p.fiscal_year,
    p.account_id,
    a.account_name,
    a.account_type,
    p.posting_date,
    t.voucher_type_name,
    p.voucher_no,
    p.other_account_id,
    o.account_name as other_account_name,
    p.debit_amount,
    p.credit_amount,
    sum(p.debit_amount - p.credit_amount) over (
        partition by p.source_database, p.account_id
        order by p.posting_date, p.line_id, p.posting_key
        rows between unbounded preceding and current row
    ) as running_balance,
    p.due_date
from postings as p
inner join {{ ref('dim_voucher_type') }} as t on p.voucher_type_id = t.voucher_type_id
left join {{ ref('dim_account') }} as a on p.account_id = a.account_id
left join {{ ref('dim_account') }} as o on p.other_account_id = o.account_id
