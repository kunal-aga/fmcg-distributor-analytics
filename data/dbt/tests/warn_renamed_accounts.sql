-- Accounts whose name differs between yearly databases. Focus sometimes gives the same ID to different accounts in different years
-- (an account created in the old database after the new one was set up), and dim_account shows the newest name for every year.
{{ config(severity='warn') }}
select account_id, string_agg(source_database || ': ' || account_name, ' | ' order by source_database) as names
from {{ ref('stg_focus__accounts') }}
where not is_group
group by account_id
having count(distinct account_name) > 1
