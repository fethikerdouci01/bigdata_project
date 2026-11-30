-- La table gold reste cohérente avec la couche silver :
-- même nombre de couples (animé, genre), même nombre de notes par genre, moyennes entre 1 et 10.
with gold as (
    select * from {{ ref('genre_ratings') }}
),

expected_notes as (
    select g.genre, count(*) as nb_notes
    from {{ ref('stg_anime_genres') }} g
    join {{ ref('stg_ratings') }} r using (anime_id)
    where r.rating is not null
    group by g.genre
)

select 'total nb_animes' as controle, null as genre
where (select sum(nb_animes) from gold) <> (select count(*) from {{ ref('stg_anime_genres') }})

union all

select 'nb_notes par genre', gold.genre
from gold
left join expected_notes e using (genre)
where gold.nb_notes <> coalesce(e.nb_notes, 0)

union all

select 'moyenne hors de [1, 10]', genre
from gold
where note_moyenne not between 1 and 10
   or note_mal_moyenne not between 1 and 10
