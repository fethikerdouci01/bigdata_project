# Projet Big Data : pipeline de données sur les animés

Pipeline de bout en bout sur Onyxia : stockage S3, transformation DuckDB/dbt, exécution Kubernetes.

## Auteurs

- KERDOUCI Fethi
- OUCHRI Ines

## Prérequis

- Un compte sur l'instance Onyxia du cours ([onyxia.adm.adaltas.cloud](https://onyxia.adm.adaltas.cloud)) avec un service
  **VSCode-python** (ou vscode-pyspark) lancé : il fournit le bucket S3 personnel, `kubectl`, la CLI `duckdb` et AWS CLI.
- Un bucket S3 personnel (stockage objet SeaweedFS, endpoint `s3.seaweedfs.adm.adaltas.cloud`).
- [uv](https://docs.astral.sh/uv/) pour l'environnement Python (Python ≥ 3.11) ; `uv sync` installe boto3, DuckDB et dbt-duckdb.
- AWS CLI (`aws s3`) avec le profil `default` rempli par le script « AWS CLI / shared profile » d'Onyxia.
- `kubectl` avec le droit de créer des Jobs, ConfigMaps et Secrets dans son namespace (pour le Job Kubernetes).

## Dataset

- **Nom** : Anime Recommendations Database (données MyAnimeList, auteur Kaggle : CooperUnion)
- **URL** : https://www.kaggle.com/datasets/CooperUnion/anime-recommendations-database
- **Téléchargé depuis** : miroir Hugging Face [`jason1966/CooperUnion_anime-recommendations-database`](https://huggingface.co/datasets/jason1966/CooperUnion_anime-recommendations-database), révision figée `646e3aa`
- **Licence** : CC0 (domaine public)
- **Date de téléchargement** : 26/11/2026
- **Taille des données brutes** : 3 168 839 octets (3,17 Mo), stockées sur S3 avec un `manifest.json` (877 octets)
  - `anime.csv` : 936 463 octets, 12 294 animés (`anime_id`, `name`, `genre`, `type`, `episodes`, `rating`, `members`)
  - `rating_sample.csv` : 2 232 376 octets, 156 595 notes de 1 470 utilisateurs (`user_id`, `anime_id`, `rating`), extrait de `rating.csv` (111 Mo) : utilisateurs dont `user_id % 50 == 0`, lignes recopiées sans modification
  - `manifest.json` : source, révision, date, empreintes SHA-256 et règle d'échantillonnage

## Problématique

Quels genres d'animés sont les mieux notés par les utilisateurs de MyAnimeList ? Le pipeline calcule, pour chacun des
43 genres, la moyenne des 125 025 notes données par un échantillon de 1 470 utilisateurs et la compare à la note moyenne MyAnimeList du
catalogue ; seuls les genres totalisant au moins 1 000 notes sont classés. Le résultat (table gold) est recalculé
indépendamment par `src/verify.py` à partir des fichiers bruts.

## Chemins S3

Bucket `user-f-kerdouci-ece`, préfixe `bigdata_project/` (endpoint `s3.seaweedfs.adm.adaltas.cloud`) :

| Couche | Chemin | Contenu |
|---|---|---|
| Brute (bronze) | `s3://user-f-kerdouci-ece/bigdata_project/bronze/` | `anime.csv`, `rating_sample.csv`, `manifest.json` |
| Traitée (silver) | `s3://user-f-kerdouci-ece/bigdata_project/silver/` | `anime.parquet`, `ratings.parquet`, `anime_genres.parquet` |
| Résultat (gold) | `s3://user-f-kerdouci-ece/bigdata_project/gold/` | `genre_ratings.parquet` (une ligne par genre) |

## Reproduction

Depuis le terminal d'un service VSCode-python sur Onyxia :

1. Code et dépendances : `git clone https://github.com/fethikerdouci01/bigdata_project.git && cd bigdata_project && uv sync`
2. Identifiants S3 (temporaires) : coller le script « AWS CLI / shared profile » d'Onyxia (Stockage de données → ⚙ du profil `default`), puis
   `unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN; export AWS_PROFILE=default S3_BUCKET=<votre-bucket>`
3. Ingestion bronze : `uv run python src/ingest/ingest.py`
4. Profilage qualité (facultatif) : `duckdb -c ".read src/sql/quality_checks.sql"`
5. Silver, gold et tests : `cd src/dbt && uv run dbt build && cd ../..`
6. Vérification indépendante : `uv run python src/verify.py` (doit afficher « OK »)
7. Benchmark CSV / Parquet : `uv run python src/benchmark.py`

Tout le pipeline en un Job Kubernetes (étapes 3, 5 et 6) : `bash k8s/create-config.sh && kubectl apply -f k8s/pipeline-job.yaml`,
puis `kubectl wait --for=condition=complete job/anime-pipeline --timeout=900s && kubectl logs job/anime-pipeline`.

Relance : chaque étape réécrit ses fichiers sur S3, on peut donc la relancer telle quelle. Si les identifiants ont expiré
(`InvalidAccessKeyId`), refaire l'étape 2 (et `bash k8s/create-config.sh` pour le Job). Pour relancer le Job :
`kubectl delete job anime-pipeline` puis `kubectl apply -f k8s/pipeline-job.yaml`.

Preuves d'exécution : captures 01 à 10 dans [`evidence/`](evidence/), avec le namespace Onyxia et la date visibles.
