-- One row per product, with sales totals across all databases (returns netted off).
with sales as (

    select
        product_id,
        count(distinct source_database || '-' || header_id) as invoice_count,
        sum(quantity_base_units) as quantity_sold_base_units,
        sum(quantity_bulk_units) as quantity_sold_bulk_units,
        sum(taxable_amount) as sales_taxable_amount,
        sum(total_amount) as sales_total_amount,
        min(voucher_date) as first_sold_date,
        max(voucher_date) as last_sold_date
    from {{ ref('sales_lines') }}
    group by all

)

select
    p.* replace (cast(p.base_units_per_bulk_unit as decimal(18, 4)) as base_units_per_bulk_unit),
    coalesce(s.invoice_count, 0) as invoice_count,
    s.quantity_sold_base_units,
    s.quantity_sold_bulk_units,
    coalesce(s.sales_taxable_amount, 0) as sales_taxable_amount,
    coalesce(s.sales_total_amount, 0) as sales_total_amount,
    s.first_sold_date,
    s.last_sold_date
from {{ ref('dim_product') }} as p
left join sales as s on p.product_id = s.product_id
