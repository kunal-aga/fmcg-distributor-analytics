-- Products (Focus mr001), latest load of each database.
with source as (

    select * from {{ source('focus', 'mr001') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    MasterId as product_id,
    trim(Name) as product_name,
    nullif(trim(Code2), '') as product_code,
    try_cast(regexp_extract(Name, '([0-9]+(\.[0-9]+)?)\s*/-', 1) as decimal(10, 2)) as mrp,
    Type & 1 = 1 as is_inventory_item,
    -- Focus keeps products in a tree: groups (mostly the manufacturing companies) have Type bit 128 clear and never transact; L2 is the parent group, -1 at the top.
    Type & 128 = 0 as is_group,
    nullif(L2, -1) as parent_id,
    Attribute & 32 = 32 as is_hidden,
    load_time
from source
where MasterId <> 0
