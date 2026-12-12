-- Accounts with postings but no row in seeds/ref_accounts.csv. Add them to the seed.
{{ config(severity='warn') }}
select distinct a.account_id, a.focus_account_name
from {{ ref('dim_account') }} as a
inner join {{ ref('fct_ledger_postings') }} as p on a.account_id = p.account_id
where not a.is_curated
