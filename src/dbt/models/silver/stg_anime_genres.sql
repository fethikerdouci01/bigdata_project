{{ config(location = layer_root('silver') ~ '/anime_genres.parquet') }}

-- Une ligne par couple (animé, genre) : la colonne genre de stg_anime contient une liste
-- « Action, Adventure, Drama » qu'on ne peut pas filtrer ni agréger telle quelle.
-- Les 62 animés sans genre (contrôle A3) n'ont aucune ligne ici.
with anime as (
    select anime_id, genre from {{ ref('stg_anime') }}
    where genre is not null
),

exploded as (
    select
        anime_id,
        trim(unnest(string_split(genre, ','))) as genre
    from anime
)

select distinct anime_id, genre
from exploded
where genre <> ''
