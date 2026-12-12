-- One row per voucher type (newest database's version). Focus numbers variants of a type within the same block of 256 (769 Purchases GST is a 768 Purchases).
with voucher_types as (

    select * from {{ ref('stg_focus__voucher_types') }}
    qualify row_number() over (partition by voucher_type_id order by source_database desc) = 1

)

select
    voucher_type_id,
    voucher_type_name,
    voucher_type_code,
    case voucher_type_id // 256 * 256
        when 256 then 'Opening balance'
        when 512 then 'Opening stock'
        when 768 then 'Purchase'
        when 1792 then 'Sale return'
        when 3328 then 'Sale'
        when 3584 then 'Journal'
        when 4608 then 'Receipt'
        when 4864 then 'Payment'
        when 5888 then 'Post-dated'
        when 6400 then 'Purchase return'
        when 7168 then 'Post-dated'
        else 'Other'
    end as voucher_group,
    voucher_type_id in (256, 512) as is_opening
from voucher_types
