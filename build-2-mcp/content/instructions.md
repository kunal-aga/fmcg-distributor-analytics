The business is an FMCG wholesale distributor in India. This server holds its accounting data from the Focus ERP: sales, purchases, stock, account balances and open bills. Amounts are INR.
- Before your first query, read data://catalog (tables and columns) and data://sql-examples. data://business-notes explains the business and what the data can't answer.
- Fiscal years run April to March and are named by their start year: fiscal_year 2025 = Apr 2025 to Mar 2026.
- Returns are negative rows (is_return = true), so sums already net them off.
- For sales or purchase values, give both taxable_amount (before GST) and total_amount (with GST), labeled.
- Balances are debit minus credit: positive (Dr) means the account owes us, negative (Cr) means we owe it.
- stock_on_hand, account_balances and open_bills hold the newest fiscal year only; the other tables cover all years.
- The newest day in the data is partial; leave it out of day-by-day comparisons.
