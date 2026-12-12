-- One row per product line on any voucher with items: sales, purchases, both kinds of return, opening stock.
-- Amounts mean the same for every voucher type; quantities and amounts carry business signs (returns negative).
with lines as (

    select l.*, t.voucher_group
    from {{ ref('stg_focus__voucher_lines') }} as l
    inner join {{ ref('stg_focus__voucher_headers') }} as h
        on l.source_database = h.source_database and l.header_id = h.header_id
    inner join {{ ref('dim_voucher_type') }} as t
        on l.voucher_type_id = t.voucher_type_id
    where l.item_line_id is not null
        and not h.is_deleted
        and not h.is_post_dated_pending

),

-- Where Focus keeps discount, taxable value and tax depends on the voucher type (checked against the ledger on Focus5077 and Focus5078).
amounts as (

    select
        l.*,
        i.quantity as focus_quantity,
        i.rate,
        i.is_bulk_unit,
        case l.voucher_group
            when 'Purchase' then i.gross_amount - i.output_2
            when 'Purchase return' then i.input_1
            else 0
        end as discount_amount,
        case l.voucher_group
            when 'Sale' then i.gross_amount - i.output_0 - i.output_1 - i.output_3
            when 'Sale return' then i.gross_amount - i.output_0 - i.output_1 - i.output_3
            when 'Purchase' then i.output_2
            when 'Purchase return' then i.gross_amount - i.input_1
            else i.gross_amount
        end as taxable_amount,
        case l.voucher_group
            when 'Sale' then i.output_0
            when 'Sale return' then i.output_0
            when 'Purchase' then i.output_3
            when 'Purchase return' then i.output_2
            else 0
        end as cgst_amount,
        case l.voucher_group
            when 'Sale' then i.output_1
            when 'Sale return' then i.output_1
            when 'Purchase' then i.output_5
            when 'Purchase return' then i.output_3
            else 0
        end as sgst_amount,
        -- Cess (e.g. on tobacco), seen once on sales in Focus5077.
        case l.voucher_group
            when 'Sale' then i.output_3
            when 'Sale return' then i.output_3
            else 0
        end as cess_amount,
        case l.voucher_group
            when 'Sale' then i.input_0 + i.input_1
            when 'Sale return' then i.input_0 + i.input_1
            when 'Purchase' then i.input_3 + i.input_5
            when 'Purchase return' then i.input_2 + i.input_3
            else 0
        end as gst_rate
    from lines as l
    inner join {{ ref('stg_focus__item_lines') }} as i
        on l.source_database = i.source_database and l.item_line_id = i.item_line_id

),

signed as (

    select
        a.*,
        -- Focus stores stock out as negative; sales read as positive.
        case when a.voucher_group in ('Sale', 'Sale return') then -1 else 1 end as quantity_sign,
        case when a.voucher_group in ('Sale return', 'Purchase return') then -1 else 1 end as amount_sign,
        a.focus_quantity * case when a.is_bulk_unit then u.base_units_per_bulk_unit else 1 end as base_quantity,
        u.bulk_unit,
        u.base_unit,
        u.base_units_per_bulk_unit
    from amounts as a
    left join {{ ref('stg_focus__product_units') }} as u
        on a.source_database = u.source_database and a.product_id = u.product_id

)

select
    source_database || '-' || line_id as item_line_key,
    source_database,
    fiscal_year,
    line_id,
    header_id,
    voucher_type_id,
    voucher_no,
    voucher_date,
    contra_account_id as counterparty_account_id,
    product_id,
    case when is_bulk_unit then bulk_unit else base_unit end as transaction_unit,
    is_bulk_unit,
    focus_quantity * quantity_sign as quantity,
    base_quantity * quantity_sign / base_units_per_bulk_unit as quantity_bulk_units,
    -- In base units: + stock in, - stock out.
    base_quantity as stock_quantity_change,
    rate,
    discount_amount * amount_sign as discount_amount,
    taxable_amount * amount_sign as taxable_amount,
    cgst_amount * amount_sign as cgst_amount,
    sgst_amount * amount_sign as sgst_amount,
    cess_amount * amount_sign as cess_amount,
    gst_rate,
    (taxable_amount + cgst_amount + sgst_amount + cess_amount) * amount_sign as total_amount
from signed
