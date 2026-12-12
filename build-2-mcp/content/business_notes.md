# Business notes

## The business
- Most sales are billed to the account "Cash (Customer)" (walk-in and counter buyers, not recorded by name). One B2B ordering-platform customer (Customer A) is most of the rest. So "top customer" is Cash first; keep it in unless asked.
- Sales happen Monday to Saturday. Compare weeks or trading days, not calendar days.
- Data starts in fiscal year 2025; earlier years are not loaded.

## Amounts
- On sales, `rate` includes GST; on purchases it excludes GST and is before discount. Use amount columns, not rate × quantity.
- `gst_rate` on the line is the rate charged at the time.
- Purchase discounts at voucher level (QPS schemes, cash discount) are not on lines: see `purchase_vouchers.voucher_discount_amount`.
- There is no cost price, so profit margin can't be computed. `estimated_stock_value` is an estimate and incomplete.

## Products
- Product names end in the MRP ("Brand B 5/-"). For brand-level questions use `base_product_name` or `product_category`.
- Match names with ILIKE. If several products match, list them and ask which one.
- `quantity` is in the line's `transaction_unit` (piece or carton). To add across lines use `quantity_base_units`; `quantity_bulk_units` is empty when there is no conversion.
- Negative stock exists (sold before the purchase was entered).

## Accounts
- `account_type`: Customer, Supplier, Supplier + Customer, Sales, Purchases, Tax, Expense, Bank/Cash, UPI. Rarely used accounts are "Uncategorized".
- Receivable: Dr balance on a Customer account. Payable: Cr balance on a Supplier account. Supplier + Customer accounts net both ways.
- In `account_statement`, Payments are money we paid (debit on their account), Receipts money we received (credit). Leave out "Opening Balances" rows when summing activity.
- `open_bills` covers only accounts kept bill by bill; use `account_balances` for the rest.

## Not in the data
Profit margin, GST return figures, salesperson, delivery, customer addresses.
