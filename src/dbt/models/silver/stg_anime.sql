{{ config(location = layer_root('silver') ~ '/anime.parquet') }}

-- Une ligne par animé, typée et nettoyée.
-- Les codes A1 à A6 renvoient aux contrôles de src/sql/quality_checks.sql.
with source as (
    select * from {{ source('bronze', 'anime') }}
),

typed as (
    select
        cast(anime_id as integer) as anime_id,
        -- A2 : entités HTML dans le nom (« Gintama&#039; » devient « Gintama' »)
        {{ decode_html_entities('trim(name)') }} as name,
        -- A3 : genre manquant laissé à NULL ; liste « Action, Comedy, ... » éclatée dans stg_anime_genres
        nullif(trim(genre), '') as genre,
        -- A4 : type manquant laissé à NULL (TV, Movie, OVA, Special, ONA, Music)
        nullif(trim(type), '') as type,
        -- A5 : « Unknown » = série en cours de diffusion, nombre d'épisodes inconnu
        try_cast(nullif(trim(episodes), 'Unknown') as integer) as episodes,
        -- A6 : note moyenne MyAnimeList manquante laissée à NULL
        try_cast(rating as double) as avg_rating,
        cast(members as integer) as members
    from source
)

select *
from typed
-- A1 : aucun doublon aujourd'hui, mais le modèle reste correct si la source en livre un jour
qualify row_number() over (partition by anime_id order by members desc) = 1
