{#
  Racine d'une couche du médaillon : s3://<S3_BUCKET>/bigdata_project/<couche>.
  La variable dbt <couche>_root (ex. --vars '{silver_root: ../../data/silver}') permet un essai sur disque.
#}
{% macro layer_root(layer) -%}
    {{ return(var(layer ~ '_root', none) or 's3://' ~ env_var('S3_BUCKET') ~ '/bigdata_project/' ~ layer) }}
{%- endmacro %}
