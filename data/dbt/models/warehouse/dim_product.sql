-- One row per product: the newest database's version, with the curated name, brand and category from the seed. Focus's group products are left out; focus_product_group names the product's group (mostly the manufacturing company), set on only some products.
with products as (

    select * from {{ ref('stg_focus__products') }}
    qualify row_number() over (partition by product_id order by source_database desc) = 1

)

select
    p.product_id,
    coalesce(r.product_name, p.product_name) as product_name,
    p.product_name as focus_product_name,
    coalesce(r.base_product_name, p.product_name) as base_product_name,
    coalesce(r.product_category, 'Uncategorized') as product_category,
    g.product_name as focus_product_group,
    r.size_measure,
    r.size_unit,
    p.mrp,
    gst.hsn_code,
    u.bulk_unit,
    u.base_unit,
    u.base_units_per_bulk_unit,
    p.is_inventory_item,
    r.product_id is not null as is_curated
from products as p
left join {{ ref('stg_focus__products') }} as g
    on p.source_database = g.source_database and p.parent_id = g.product_id
left join {{ ref('stg_focus__product_units') }} as u
    on p.source_database = u.source_database and p.product_id = u.product_id
left join {{ ref('stg_focus__product_gst') }} as gst
    on p.source_database = gst.source_database and p.product_id = gst.product_id
left join {{ ref('ref_products') }} as r
    on p.product_id = r.product_id
where not p.is_group
