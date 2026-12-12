# SQL examples (DuckDB)

## Monthly sales in fiscal year 2025
```sql
select month_start,
       sum(taxable_amount) as taxable_amount,
       sum(total_amount) as total_amount,
       count(*) filter (where not is_return) as invoices
from marts.sales_invoices
where fiscal_year = 2025
group by month_start
order by month_start
```

## Top 10 customers in fiscal year 2025
```sql
select customer_name, count(*) as invoices, sum(taxable_amount) as taxable_amount, sum(total_amount) as total_amount
from marts.sales_invoices
where fiscal_year = 2025
group by customer_name
order by total_amount desc
limit 10
```

## Top 10 brands by sales
```sql
select base_product_name, product_category,
       sum(quantity_base_units) as quantity_base_units,
       sum(taxable_amount) as taxable_amount, sum(total_amount) as total_amount
from marts.sales_lines
group by all
order by total_amount desc
limit 10
```

## Last 10 sales of a product
Shows how the price varies by customer, date and quantity. Sales `rate` includes GST.
```sql
select voucher_date, voucher_no, customer_name, quantity, transaction_unit, rate, taxable_amount, total_amount
from marts.sales_lines
where product_name ilike '%brand a 100%' and not is_return
order by voucher_date desc, header_id desc
limit 10
```

## Who owes us the most
```sql
select account_name, account_type, balance, last_transaction_date
from marts.account_balances
where account_type in ('Customer', 'Supplier + Customer') and balance > 0
order by balance desc
limit 10
```

## Oldest bills customers haven't paid
```sql
select account_name, voucher_no, bill_date, bill_amount, open_amount, days_past_due
from marts.open_bills
where account_type in ('Customer', 'Supplier + Customer') and open_side = 'Dr'
order by days_past_due desc
limit 10
```

## Last 5 payments with an account
Payments: we paid them. Receipts: they paid us. `other_account_name` is the bank or cash account used.
```sql
select posting_date, voucher_type_name, voucher_no, other_account_name, debit_amount, credit_amount
from marts.account_statement
where account_name ilike '%supplier b%' and voucher_type_name in ('Payments', 'Receipts')
order by posting_date desc
limit 5
```

## How current is the data
```sql
select max(posting_date) as newest_date from marts.account_statement
```
