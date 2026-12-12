-- Bulk and base unit per product (Focus units), latest load of each database.
with source as (

    select * from {{ source('focus', 'units') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    MasterId as product_id,
    nullif(trim(Units0), '') as bulk_unit,
    nullif(trim(Units13), '') as base_unit,
    nullif(Conversion0, 0) as base_units_per_bulk_unit,
    load_time
from source
