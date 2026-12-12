-- One row per voucher (Focus header), latest load of each database.
with source as (

    select * from {{ source('focus', 'header') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    HeaderId as header_id,
    VoucherType as voucher_type_id,
    trim(VoucherNo) as voucher_no,
    -- On or after the line date; probably when the voucher was entered or last edited. Use voucher_lines.voucher_date as the voucher date.
    {{ focus_to_date('Date_') }} as entry_date,
    Login as entered_by,
    coalesce(Login like 'su-%', false) as is_deleted,
    -- Post-dated voucher not yet due (per the old project's notes; never set in Focus5077).
    {{ focus_binary_to_int('Flags') }} & 128 = 128 as is_post_dated_pending,
    NoEntries as line_count,
    load_time
from source
