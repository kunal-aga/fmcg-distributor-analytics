-- Products with item lines but no row in seeds/ref_products.csv. Add them to the seed.
{{ config(severity='warn') }}
select distinct p.product_id, p.focus_product_name
from {{ ref('dim_product') }} as p
inner join {{ ref('fct_item_lines') }} as f on p.product_id = f.product_id
where not p.is_curated
