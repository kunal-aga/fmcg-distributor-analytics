-- Vouchers whose Focus date fell outside their database's fiscal year (a mistyped year) and was moved into it. Fix the date in Focus if possible.
{{ config(severity='warn') }}
select distinct source_database, voucher_type_id, voucher_no, focus_voucher_date, voucher_date
from {{ ref('stg_focus__voucher_lines') }}
where is_voucher_date_corrected
