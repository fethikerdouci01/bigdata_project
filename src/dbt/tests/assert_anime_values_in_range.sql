-- Valeurs numériques plausibles : au moins 1 épisode, note moyenne entre 1 et 10, membres positifs.
-- Les NULL (épisodes inconnus, notes absentes) sont acceptés.
select anime_id, episodes, avg_rating, members
from {{ ref('stg_anime') }}
where episodes < 1
   or avg_rating not between 1 and 10
   or members < 0
