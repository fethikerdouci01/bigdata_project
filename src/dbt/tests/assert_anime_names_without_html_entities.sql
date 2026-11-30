-- Contrôle A2 après nettoyage : plus aucun nom ne doit contenir d'entité HTML (&#039; &quot; &amp; ...).
select anime_id, name
from {{ ref('stg_anime') }}
where regexp_matches(name, '&(#[0-9]+|[a-zA-Z]+);')
