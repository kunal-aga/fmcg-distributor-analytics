-- Focus packs a date into one number: (year - 1950) * 416 + month * 32 + day, so day 31733 is 2026-03-21. 0 means no date.
{% macro focus_to_date(column) -%}
    case when {{ column }} > 0 then make_date(1950 + {{ column }} // 416, ({{ column }} % 416) // 32, {{ column }} % 32) end
{%- endmacro %}
