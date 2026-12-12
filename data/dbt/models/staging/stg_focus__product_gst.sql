-- GST details per product (Focus u0001, the product's GST extra fields), latest load of each database.
with source as (

    select * from {{ source('focus', 'u0001') }}
    qualify load_time = max(load_time) over (partition by database)

),

hsn as (

    select
        *,
        -- HSNSACYH is text; HSNCodeYH is a number, so it loses leading zeros (0902 tea reads 902).
        coalesce(nullif(trim(cast(HSNSACYH as varchar)), ''), cast(nullif(HSNCodeYH, 0) as varchar)) as hsn_raw
    from source

)

select
    database as source_database,
    ExtraId as product_id,
    -- HSN codes have an even number of digits, so an odd-length code lost its leading zero.
    lpad(hsn_raw, cast(length(hsn_raw) + length(hsn_raw) % 2 as integer), '0') as hsn_code,
    -- The master's current rates; the rate on each line (fct_item_lines.gst_rate) is what was charged.
    cast(CGSTYH as decimal(5, 2)) as cgst_rate,
    cast(SGSTYH as decimal(5, 2)) as sgst_rate,
    load_time
from hsn
