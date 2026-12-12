-- Voucher types (Focus vtypes), latest load of each database.
with source as (

    select * from {{ source('focus', 'vtypes') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    VoucherType as voucher_type_id,
    trim(Name) as voucher_type_name,
    trim(Vt) as voucher_type_code,
    VoucherSeries as voucher_series,
    "Sequence" as sequence_no,
    load_time
from source
