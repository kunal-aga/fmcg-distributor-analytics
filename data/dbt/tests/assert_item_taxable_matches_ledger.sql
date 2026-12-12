-- Each voucher's item-line amounts equal what Focus posts to the sales or purchases ledger on that voucher.
-- Purchase returns post the amount with GST to purchases (no separate GST lines), so they compare on total_amount.
with items as (

    select
        f.source_database,
        f.header_id,
        sum(case when t.voucher_group = 'Purchase return' then f.total_amount else f.taxable_amount end) as item_amount
    from {{ ref('fct_item_lines') }} as f
    inner join {{ ref('dim_voucher_type') }} as t on f.voucher_type_id = t.voucher_type_id
    where not t.is_opening
    group by all

),

-- The ledger account the item lines post to (SALES, PURCHASES).
item_accounts as (

    select distinct source_database, header_id, account_id
    from {{ ref('stg_focus__voucher_lines') }}
    where item_line_id is not null

),

ledger as (

    select p.source_database, p.header_id, sum(p.credit_amount - p.debit_amount) as ledger_amount
    from {{ ref('fct_ledger_postings') }} as p
    inner join item_accounts as a
        on p.source_database = a.source_database and p.header_id = a.header_id and p.account_id = a.account_id
    group by all

)

select i.*, l.ledger_amount
from items as i
left join ledger as l
    on i.source_database = l.source_database and i.header_id = l.header_id
where abs(abs(i.item_amount) - abs(coalesce(l.ledger_amount, 0))) > 1
