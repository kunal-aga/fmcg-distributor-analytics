-- One row per account with postings in the newest database (its opening balance plus this year's postings).
-- balance = debit - credit: positive is a debit balance (a customer owes us, cash in hand), negative a credit balance (we owe).
with postings as (

    select
        p.* replace (
            cast(p.debit_amount as decimal(18, 2)) as debit_amount,
            cast(p.credit_amount as decimal(18, 2)) as credit_amount
        ),
        t.is_opening
    from {{ ref('fct_ledger_postings') }} as p
    inner join {{ ref('dim_voucher_type') }} as t on p.voucher_type_id = t.voucher_type_id
    where p.source_database = (select max(source_database) from {{ ref('fct_ledger_postings') }})

),

balances as (

    select
        source_database,
        account_id,
        sum(debit_amount) as debit_amount,
        sum(credit_amount) as credit_amount,
        sum(debit_amount - credit_amount) as balance,
        max(posting_date) filter (where not is_opening) as last_transaction_date
    from postings
    group by all

)

select
    b.source_database,
    b.account_id,
    a.account_name,
    a.account_type,
    a.credit_days,
    b.debit_amount,
    b.credit_amount,
    b.balance,
    case when b.balance > 0 then 'Dr' when b.balance < 0 then 'Cr' end as balance_side,
    b.last_transaction_date
from balances as b
left join {{ ref('dim_account') }} as a on b.account_id = a.account_id
