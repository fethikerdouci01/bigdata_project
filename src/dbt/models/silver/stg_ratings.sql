{{ config(location = layer_root('silver') ~ '/ratings.parquet') }}

-- Une ligne par couple (utilisateur, animé).
-- Les codes R1 à R3 renvoient aux contrôles de src/sql/quality_checks.sql.
with source as (
    select * from {{ source('bronze', 'rating_sample') }}
),

typed as (
    select
        cast(user_id as integer) as user_id,
        cast(anime_id as integer) as anime_id,
        cast(rating as integer) as raw_rating
    from source
)

select
    user_id,
    anime_id,
    -- R1 : -1 signifie « vu mais pas noté » : remplacé par NULL pour ne pas fausser les moyennes
    case when raw_rating between 1 and 10 then raw_rating end as rating,
    raw_rating between 1 and 10 as is_rated
from typed
-- R3 : aucun doublon aujourd'hui ; en cas de doublon on garde la note la plus haute
qualify row_number() over (partition by user_id, anime_id order by raw_rating desc) = 1
