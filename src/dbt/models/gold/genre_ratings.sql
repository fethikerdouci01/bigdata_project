{{ config(location = layer_root('gold') ~ '/genre_ratings.parquet') }}

-- Question : quels genres d'animés sont les mieux notés par les utilisateurs de MyAnimeList ?
-- Une ligne par genre. Une note d'utilisateur compte pour chaque genre de l'animé noté
-- (un animé « Action, Drama » compte dans Action et dans Drama).
with genres as (
    select anime_id, genre from {{ ref('stg_anime_genres') }}
),

anime as (
    select anime_id, avg_rating from {{ ref('stg_anime') }}
),

-- Notes réellement données (les -1 « vu mais pas noté » sont NULL depuis la couche silver)
ratings as (
    select user_id, anime_id, rating from {{ ref('stg_ratings') }}
    where rating is not null
),

catalogue as (
    select
        g.genre,
        count(*) as nb_animes,
        avg(a.avg_rating) as note_mal_moyenne
    from genres g
    join anime a using (anime_id)
    group by g.genre
),

notes as (
    select
        g.genre,
        count(distinct r.anime_id) as nb_animes_notes,
        count(*) as nb_notes,
        count(distinct r.user_id) as nb_utilisateurs,
        avg(r.rating) as note_moyenne
    from genres g
    join ratings r using (anime_id)
    group by g.genre
),

joined as (
    select
        c.genre,
        c.nb_animes,
        coalesce(n.nb_animes_notes, 0) as nb_animes_notes,
        coalesce(n.nb_notes, 0) as nb_notes,
        coalesce(n.nb_utilisateurs, 0) as nb_utilisateurs,
        n.note_moyenne,
        c.note_mal_moyenne,
        n.note_moyenne - c.note_mal_moyenne as ecart_vs_mal,
        coalesce(n.nb_notes, 0) >= {{ var('min_notes') }} as est_classe
    from catalogue c
    left join notes n using (genre)
)

select
    -- Classement des genres assez notés ; NULL pour les autres
    case when est_classe then
        rank() over (order by case when est_classe then note_moyenne end desc nulls last)
    end as rang,
    *
from joined
order by rang nulls last, genre
