-- One row per product with stock movements in the newest database (its opening stock plus this year's movements).
-- Value is an estimate: Focus has no cost price, so it uses the latest purchase rate across all databases.
with movements as (

    select * from {{ ref('fct_item_lines') }}
    where source_database = (select max(source_database) from {{ ref('fct_item_lines') }})

),

stock as (

    select
        source_database,
        product_id,
        sum(stock_quantity_change) as stock_base_units,
        max(voucher_date) as last_movement_date
    from movements
    group by all

),

last_purchase as (

    select
        f.product_id,
        f.voucher_date as last_purchase_date,
        f.taxable_amount / f.stock_quantity_change as last_purchase_rate_per_base_unit
    from {{ ref('fct_item_lines') }} as f
    inner join {{ ref('dim_voucher_type') }} as t on f.voucher_type_id = t.voucher_type_id
    where t.voucher_group = 'Purchase' and f.stock_quantity_change > 0
    qualify row_number() over (partition by f.product_id order by f.voucher_date desc, f.line_id desc) = 1

)

select
    s.source_database,
    s.product_id,
    p.product_name,
    p.base_product_name,
    p.product_category,
    p.base_unit,
    p.bulk_unit,
    cast(s.stock_base_units as decimal(18, 2)) as stock_base_units,
    cast(s.stock_base_units / p.base_units_per_bulk_unit as decimal(18, 4)) as stock_bulk_units,
    s.last_movement_date,
    lp.last_purchase_date,
    cast(lp.last_purchase_rate_per_base_unit as decimal(18, 2)) as last_purchase_rate_per_base_unit,
    cast(s.stock_base_units * lp.last_purchase_rate_per_base_unit as decimal(18, 2)) as estimated_stock_value
from stock as s
left join {{ ref('dim_product') }} as p on s.product_id = p.product_id
left join last_purchase as lp on s.product_id = lp.product_id
