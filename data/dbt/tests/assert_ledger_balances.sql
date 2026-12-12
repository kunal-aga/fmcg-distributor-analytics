-- Debits equal credits in every database.
select source_database, sum(debit_amount) - sum(credit_amount) as difference
from {{ ref('fct_ledger_postings') }}
group by 1
having abs(difference) > 1
