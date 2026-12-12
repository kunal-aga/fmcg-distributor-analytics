-- One row per sales invoice or sales return, all databases.
select
    source_database,
    header_id,
    voucher_no,
    voucher_date,
    fiscal_year,
    month_start,
    voucher_type_name,
    is_return,
    customer_id,
    customer_name,
    customer_type,
    count(*) as line_count,
    sum(taxable_amount) as taxable_amount,
    sum(cgst_amount) as cgst_amount,
    sum(sgst_amount) as sgst_amount,
    sum(cess_amount) as cess_amount,
    sum(total_amount) as total_amount
from {{ ref('sales_lines') }}
group by all
