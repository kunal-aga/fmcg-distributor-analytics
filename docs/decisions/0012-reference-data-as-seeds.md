# 0012. Curated reference data as dbt seeds

Build: 2 · Status: accepted

## Context
Focus product names carry the retail price ("Brand B 5/-") and no reliable brand or category, and its account types are too coarse for questions such as "all suppliers". Build 1 kept curated product and account masters in Excel and loaded them into Azure SQL with a script.

## Options considered
- Excel sheets loaded by script: edited outside version control, untested.
- Tables maintained in a database: no review step.
- dbt seeds: CSV files in Git.

## Decision
`ref_products` and `ref_accounts` are seeds keyed by the Focus master ID, and the CSV in Git is the master copy. Accepted-values tests guard the categories and types, one test checks a base product has one category, and warning tests list products and accounts not yet curated.

## Consequences
Curation is reviewed in pull requests and versioned. About half the products are uncurated, but they make up about 1% of sales, and uncurated accounts fall back to their Focus group.
