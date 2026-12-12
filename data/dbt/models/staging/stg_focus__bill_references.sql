-- Bill-wise references (Focus Refrn), latest load of each database: every bill on a bill-wise account and every amount set against it.
-- Only accounts kept bill by bill have rows (mostly suppliers and credit customers). Per account, amounts sum to the account's balance.
with source as (

    select * from {{ source('focus', 'Refrn') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    -- The voucher line (voucher_lines.bill_ref_id points here). One line can settle several bills, so a row is bill_ref_id plus bill_id.
    RefId as bill_ref_id,
    -- Ref has bit 31 set on the row that opens a bill; the rest of Ref is the bill number, shared by the bill and everything set against it.
    Ref & 2147483647 as bill_id,
    Ref < 0 as is_new_bill,
    Code as account_id,
    {{ focus_to_date('Date_') }} as reference_date,
    {{ focus_to_date('DueDate') }} as due_date,
    -- Positive = credit, as in voucher_lines.
    Amount as amount,
    load_time
from source
