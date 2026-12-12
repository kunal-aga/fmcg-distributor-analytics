-- Fails for any base product that has more than one category in ref_products.
select
    base_product_name,
    count(distinct product_category) as categories
from {{ ref('ref_products') }}
group by base_product_name
having count(distinct product_category) > 1
