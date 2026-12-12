-- Some Focus columns are SQL Server binary(n) (e.g. header.Flags 0x0006), read from Parquet as BLOB. This reads the bytes as a big-endian integer: 0x0006 is 6.
{% macro focus_binary_to_int(column) -%}
    cast('0x' || hex({{ column }}) as bigint)
{%- endmacro %}
