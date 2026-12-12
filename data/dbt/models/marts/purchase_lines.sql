-- One row per purchase line, all databases; purchase returns are negative rows.
select
    f.source_database,
    f.header_id,
    f.voucher_no,
    f.voucher_date,
    f.fiscal_year,
    d.month_start,
    t.voucher_type_name,
    t.voucher_group = 'Purchase return' as is_return,
    f.counterparty_account_id as supplier_id,
    a.account_name as supplier_name,
    f.product_id,
    p.product_name,
    p.base_product_name,
    p.product_category,
    p.hsn_code,
    f.transaction_unit,
    cast(f.quantity as decimal(18, 2)) as quantity,
    cast(f.quantity_bulk_units as decimal(18, 4)) as quantity_bulk_units,
    cast(f.stock_quantity_change as decimal(18, 2)) as quantity_base_units,
    cast(f.rate as decimal(18, 2)) as rate,
    cast(f.discount_amount as decimal(18, 2)) as discount_amount,
    cast(f.taxable_amount as decimal(18, 2)) as taxable_amount,
    cast(f.cgst_amount as decimal(18, 2)) as cgst_amount,
    cast(f.sgst_amount as decimal(18, 2)) as sgst_amount,
    cast(f.cess_amount as decimal(18, 2)) as cess_amount,
    cast(f.gst_rate as decimal(5, 2)) as gst_rate,
    cast(f.total_amount as decimal(18, 2)) as total_amount
from {{ ref('fct_item_lines') }} as f
inner join {{ ref('dim_voucher_type') }} as t on f.voucher_type_id = t.voucher_type_id
left join {{ ref('dim_date') }} as d on f.voucher_date = d.date_day
left join {{ ref('dim_account') }} as a on f.counterparty_account_id = a.account_id
left join {{ ref('dim_product') }} as p on f.product_id = p.product_id
where t.voucher_group in ('Purchase', 'Purchase return')
