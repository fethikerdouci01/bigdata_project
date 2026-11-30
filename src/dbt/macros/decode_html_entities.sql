{#
  Décode les entités HTML présentes dans les noms d'animés (contrôle A2 de src/sql/quality_checks.sql).
  Seules &#039; &quot; &gt; et &amp; apparaissent dans les données ; &lt; et &apos; sont ajoutées par sécurité.
  &amp; est traitée en dernier pour ne pas décoder deux fois une chaîne comme « &amp;quot; ».
#}
{% macro decode_html_entities(expr) -%}
    replace(replace(replace(replace(replace(replace({{ expr }},
        '&#039;', ''''), '&apos;', ''''), '&quot;', '"'), '&lt;', '<'), '&gt;', '>'), '&amp;', '&')
{%- endmacro %}
