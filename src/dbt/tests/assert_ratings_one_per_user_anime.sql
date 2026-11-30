-- Contrôle R3 : un utilisateur ne note un animé qu'une seule fois.
select user_id, anime_id, count(*) as occurrences
from {{ ref('stg_ratings') }}
group by user_id, anime_id
having count(*) > 1
