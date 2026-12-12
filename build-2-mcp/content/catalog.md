# Tables (schema marts)

Each Focus database holds one fiscal year (`source_database`, `fiscal_year`). IDs (`product_id`, `account_id`, `customer_id`, `supplier_id`) are Focus master IDs; names are cleaned-up current names.

- `sales_lines`: one row per sales line, all years; returns are negative rows. Quantity in the line's unit, in base units and in bulk units; amounts before and with GST.
- `sales_invoices`: one row per sales invoice or sales return, all years (no need for COUNT(DISTINCT)).
- `purchase_lines`: one row per purchase line, all years; returns are negative rows. `discount_amount` is the line discount.
- `purchase_vouchers`: one row per purchase voucher or return, all years. `voucher_amount` is what posts to the supplier; `voucher_discount_amount` is the voucher-level discount (QPS, cash discount).
- `stock_on_hand`: stock per product, newest year only. `estimated_stock_value` uses the latest purchase rate (Focus has no cost price).
- `account_balances`: balance per account, newest year only (opening balance plus postings). `balance` = debit - credit.
- `account_statement`: every posting per account with its running balance within each year, all years. Includes opening balances.
- `open_bills`: bills still open on accounts kept bill by bill, newest year only. `open_amount` = debit - credit; `days_past_due` counts from the due date (bill date if none) to `as_of_date`.
- `products`: one row per product with its sales totals across all years.
