-- Accounts: customers, suppliers and ledgers (Focus mr000), latest load of each database.
with source as (

    select * from {{ source('focus', 'mr000') }}
    qualify load_time = max(load_time) over (partition by database)

)

select
    database as source_database,
    MasterId as account_id,
    trim(Name) as account_name,
    nullif(trim(Code2), '') as account_code,
    -- Focus's account type (e.g. 19 creditor, 23 expense, 32 cash, 33 bank, 35 debtor); the low 7 bits of Type.
    Type & 127 as focus_account_type_code,
    CreditDays as credit_days,
    -- Focus keeps accounts in a tree: groups (SUNDRY DEBTORS, CASH & BANK ACCOUNT) have Type bit 128 clear and never post; L2 is the parent group, -1 at the top.
    Type & 128 = 0 as is_group,
    nullif(L2, -1) as parent_id,
    Attribute & 32 = 32 as is_hidden,
    load_time
from source
