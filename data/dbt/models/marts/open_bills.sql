-- One row per bill still open on a bill-wise account in the newest database (Focus Refrn), including bills carried over in opening balances.
-- open_amount = debit - credit, like account_balances: positive (Dr) the account owes us, negative (Cr) we owe it.
with refs as (

    select * replace (cast(amount as decimal(18, 2)) as amount)
    from {{ ref('stg_focus__bill_references') }}
    where source_database = (select max(source_database) from {{ ref('stg_focus__bill_references') }})

),

bills as (

    select
        source_database,
        account_id,
        bill_id,
        -sum(amount) as open_amount,
        -sum(amount) filter (where is_new_bill) as bill_amount,
        min(reference_date) filter (where is_new_bill) as bill_date,
        min(due_date) filter (where is_new_bill) as due_date,
        min(bill_ref_id) filter (where is_new_bill) as bill_ref_id
    from refs
    group by all
    having abs(sum(amount)) >= 0.01

),

-- The voucher that raised the bill, and the newest date in the data (the day ingestion ran).
bill_vouchers as (

    select source_database, bill_ref_id, any_value(voucher_type_id) as voucher_type_id, any_value(voucher_no) as voucher_no
    from {{ ref('stg_focus__voucher_lines') }}
    where bill_ref_id is not null
    group by all

),

as_of as (

    select source_database, max(voucher_date) as as_of_date
    from {{ ref('stg_focus__voucher_lines') }}
    group by all

)

select
    b.source_database,
    b.account_id,
    a.account_name,
    a.account_type,
    b.bill_id,
    t.voucher_type_name,
    v.voucher_no,
    b.bill_date,
    b.due_date,
    b.bill_amount,
    b.open_amount,
    case when b.open_amount > 0 then 'Dr' else 'Cr' end as open_side,
    d.as_of_date,
    d.as_of_date - coalesce(b.due_date, b.bill_date) as days_past_due
from bills as b
left join bill_vouchers as v on b.source_database = v.source_database and b.bill_ref_id = v.bill_ref_id
left join {{ ref('dim_voucher_type') }} as t on v.voucher_type_id = t.voucher_type_id
left join {{ ref('dim_account') }} as a on b.account_id = a.account_id
left join as_of as d on b.source_database = d.source_database
