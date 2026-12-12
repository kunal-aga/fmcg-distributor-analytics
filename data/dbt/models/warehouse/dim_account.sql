-- One row per account: the newest database's version, with the curated name and type from the seed. Focus's group accounts are left out; focus_account_group names the account's group.
with accounts as (

    select * from {{ ref('stg_focus__accounts') }}
    qualify row_number() over (partition by account_id order by source_database desc) = 1

)

select
    a.account_id,
    coalesce(r.account_name, a.account_name) as account_name,
    a.account_name as focus_account_name,
    coalesce(r.account_type, 'Uncategorized') as account_type,
    g.account_name as focus_account_group,
    a.focus_account_type_code,
    a.credit_days,
    r.account_id is not null as is_curated
from accounts as a
left join {{ ref('stg_focus__accounts') }} as g
    on a.source_database = g.source_database and a.parent_id = g.account_id
left join {{ ref('ref_accounts') }} as r
    on a.account_id = r.account_id
where not a.is_group
