# Decoding the ERP

Focus ERP has no documented schema. I recovered what its tables mean from SQL Server traces of the Focus app, checked them against screenshots, and corrected them again by reconciling production data to the ERP's own totals. The date format took three attempts and is the clearest example of the method.

## The method, through the date format

1. **AI discovery (March 2026).** An automated discovery pass over a backup restored in local Docker called the integer dates a "blocker" and guessed days since 1900 or 1988. It also called eight undocumented `Tags` columns "critical", reported a sales total orders of magnitude too large, and said only 27 products were inventory items. All four claims were wrong.
2. **Traces and screenshots (late March).** I recorded SQL Profiler traces while clicking known screens in Focus (open an invoice, edit it, a ledger, the stock ledger) and mapped each query to the click. One invoice on a screenshot gave the anchor 31733 = 21 March 2026, and build 1's views assumed a straight line from that anchor. This produced 22 trace-backed business rules.
3. **Production review (October, build 2).** Prod showed the last day as 5 November when it was 26 October, and the first day of the fiscal year as 10 February instead of 1 April. No day number was ever divisible by 32 and every month field was between 1 and 12, which gave the format away: the date is packed.

```
date_number = (year - 1950) * 416 + month * 32 + day        0 means no date
```

The macro [`focus_to_date`](dbt/macros/focus_to_date.sql) decodes it in staging.

## Rules that change answers if missed

| Topic | Rule |
|---|---|
| Line amounts | `data.Amount1` is a ledger posting placed on the first product row, not the line's amount; use `indta.Gross` |
| Customer on a sale | `data.BookNo`, not `data.Code` (that is the SALES ledger) |
| Voucher date | `data.Date_` is the voucher date; `header.Date_` is when it was entered or edited |
| Raw signs | Positive means credit; a voucher's balance postings sum to zero |
| Tax and discount columns | `indta.Input0–6` and `Output0–11` mean different things per voucher type (table below); the mapping was proved by matching item-level CGST and SGST to the ledger, to the paisa |
| Account tree | `Type & 128` marks a leaf account, not an active one; the useful type code is `Type & 127`; `L2` is the parent group |
| Voucher types | Numbered in blocks of 256 (256 opening balances, 512 opening stock, 768 purchase, 769 a purchase variant) |
| Bill references | The sign is in the top bit (`Ref & 0x7fffffff`), with a sentinel value for "on account" |
| Binary flags | `binary(n)` columns arrive in Parquet as bytes; [`focus_binary_to_int`](dbt/macros/focus_binary_to_int.sql) reads them as big-endian integers |
| Cost price | Focus has none: a sale's stock value equals its selling amount, so margin can't be computed |
| Edits and deletes | Edited and deleted vouchers move to `*deleted` tables, so the "su" login marker never matches; history can't be rebuilt from the live tables |
| Yearly databases | One database per fiscal year; master IDs can be reused for a different account in another year |

How the tax columns map, per voucher type (implemented in [`fct_item_lines`](dbt/models/warehouse/fct_item_lines.sql)):

| Voucher type | `Gross` | Discount | Taxable value | CGST rate / amount | SGST rate / amount |
|---|---|---|---|---|---|
| Sales, sales returns | Includes GST | None | `Gross` − CGST − SGST − cess | `Input0` / `Output0` | `Input1` / `Output1` |
| Purchases | Excludes GST, before discount | % `Input0`/`Output0`, amount `Input1`/`Output1` | `Output2` | `Input3` / `Output3` | `Input5` / `Output5` |
| Purchase returns | Excludes GST, before discount | Amount `Input1` | `Gross` − `Input1` | `Input2` / `Output2` | `Input3` / `Output3` |
| Opening stock | Quantity × rate | None | `Gross` | None | None |

The purchase-return row was wrong at first: the model assumed returns carry no discount, and a prod reconciliation failed until the mapping was fixed from the return lines in both years.

## What the review left documented, not fixed

Twelve source issues are listed with their impact, for example:
- Three invoices had a mistyped year (2156); staging moves them into their database's fiscal year and a warning test lists them.
- A master ID meant different accounts in different years; the newest name wins and a warning test lists them.
- Carton conversions are wrong on 2 of about 540 sold products, about 0.1% of sales.
- The new year's opening balances differ from the old year's closings for some accounts and products, because old-year books were edited after rollover.
