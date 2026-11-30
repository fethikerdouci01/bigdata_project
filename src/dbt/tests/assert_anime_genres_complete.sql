-- Aucun genre perdu à l'éclatement : pour chaque animé, stg_anime_genres doit contenir autant de lignes
-- que de genres distincts dans la liste d'origine.
-- Les doublons dans la liste sont comptés une fois : la source contient « Comedy, Sci-Fi, Shounen, Shounen »
-- (anime_id 28367), trouvé par ce test.
with expected as (
    select anime_id, count(distinct trim(item)) as genres_expected
    from (
        select anime_id, unnest(string_split(genre, ',')) as item
        from {{ ref('stg_anime') }}
        where genre is not null
    )
    group by anime_id
),

actual as (
    select anime_id, count(*) as genres_actual
    from {{ ref('stg_anime_genres') }}
    group by anime_id
)

select e.anime_id, e.genres_expected, coalesce(a.genres_actual, 0) as genres_actual
from expected e
left join actual a using (anime_id)
where e.genres_expected <> coalesce(a.genres_actual, 0)
