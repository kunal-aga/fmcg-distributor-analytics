# 0003. Put every business rule in the warehouse layer; marts only join and sum

Build: 2 · Status: accepted

## Context
In build 1 the business rules lived in three places: SQL views, the SQL inside each skill, and the prompts. A fix in one place often missed the others. Build 1's own architecture review had already ranked a semantic layer as the right long-term bet. The rules are not obvious: Focus packs dates into integers, reuses tax columns with different meanings per voucher type, stores credits as positive, and keeps edited and deleted vouchers elsewhere ([ERP decoding](../../data/erp-decoding.md)).

## Options considered
- Rules in prompts and tool SQL, as in build 1: fast to change, impossible to test.
- Separate sales and purchase facts: simpler models, but the tax-slot logic would be split across them.
- An intermediate layer between staging and marts: more structure than a project this size needs.
- A Kimball star at the finest grain, with all rules in it.

## Decision
Staging only decodes, renames and types (no joins). The warehouse holds every rule: business signs, the tax-slot mapping per voucher type, excluded vouchers, corrected dates, and the choice of the newest database for positions. Marts only join, rename and sum warehouse models. Key reconciliations are dbt tests that fail the evening run.

## Consequences
A rule is fixed once, and the LLM reads plain, business-named marts. Tests caught real defects, for example a purchase-return discount mapping that a prod reconciliation exposed. The cost is that a rule change is a dbt change and a PR, never a quick prompt edit.
