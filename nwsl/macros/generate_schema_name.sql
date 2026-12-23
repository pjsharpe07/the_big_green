{#
    Use a model's custom schema name as-is (nwsl_staging, not main_nwsl_staging).
    Models without a custom schema fall back to the profile's schema (main).
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
