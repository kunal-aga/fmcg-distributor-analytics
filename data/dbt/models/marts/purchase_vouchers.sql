-- One row per purchase voucher or purchase return, all databases.
-- voucher_amount is what the voucher charges the supplier (credit; debit on returns), leaving out cash paid on the same voucher.
-- It is lower than the lines' total when the voucher carries voucher-level discounts (QPS, cash discount) or rounding.
with lines as (

    select
        source_database,
        header_id,
        voucher_no,
        voucher_date,
        fiscal_year,
        month_start,
        voucher_type_name,
        is_return,
        supplier_id,
        supplier_name,
        count(*) as line_count,
        sum(discount_amount) as line_discount_amount,
        sum(taxable_amount) as taxable_amount,
        sum(cgst_amount) as cgst_amount,
        sum(sgst_amount) as sgst_amount,
        sum(cess_amount) as cess_amount,
        sum(total_amount) as lines_total_amount
    from {{ ref('purchase_lines') }}
    group by all

),

supplier_postings as (

    select
        source_database,
        header_id,
        account_id as supplier_id,
        sum(cast(credit_amount as decimal(18, 2))) as supplier_credit,
        sum(cast(debit_amount as decimal(18, 2))) as supplier_debit
    from {{ ref('fct_ledger_postings') }}
    group by all

),

voucher_amounts as (

    select
        l.*,
        -- No supplier posting when a scheme (QPS) covers the whole voucher.
        coalesce(case when l.is_return then -s.supplier_debit else s.supplier_credit end, 0) as voucher_amount
    from lines as l
    left join supplier_postings as s
        on l.source_database = s.source_database and l.header_id = s.header_id and l.supplier_id = s.supplier_id

)

select
    * exclude (voucher_amount),
    lines_total_amount - voucher_amount as voucher_discount_amount,
    voucher_amount
from voucher_amounts
