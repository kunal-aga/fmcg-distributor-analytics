-- Quantity, rate and tax per item line (Focus indta), latest load of each database.
-- input_n / output_n keep Focus's slot names: their meaning (discount, taxable value, CGST, SGST) depends on the voucher type. fct_item_lines applies it.
with source as (

    select * from {{ source('focus', 'indta') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    SalesId as item_line_id,
    -- In the line's unit (bulk if is_bulk_unit). Negative = stock out (sale), positive = stock in (purchase).
    Quantity as quantity,
    Rate as rate,
    -- Includes GST on sales; excludes GST on purchases.
    Gross as gross_amount,
    StockValue as stock_value,
    {{ focus_binary_to_int('Unit') }} = 1 as is_bulk_unit,
    Input0 as input_0,
    Input1 as input_1,
    Input2 as input_2,
    Input3 as input_3,
    Input4 as input_4,
    Input5 as input_5,
    Output0 as output_0,
    Output1 as output_1,
    Output2 as output_2,
    Output3 as output_3,
    Output4 as output_4,
    Output5 as output_5,
    load_time
from source
