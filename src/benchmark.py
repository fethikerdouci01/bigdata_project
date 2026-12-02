"""Benchmark : mêmes requêtes sur les CSV bruts (bronze) et sur les fichiers Parquet (silver), lus sur S3 par DuckDB.

Justifie le choix du format Parquet pour les couches silver et gold : taille stockée et temps de requête.
Chaque mesure ouvre une nouvelle connexion DuckDB (pas de cache entre deux essais) ; on garde la médiane.
Le script vérifie aussi que les deux formats donnent exactement le même résultat.

Usage (depuis la racine du dépôt, sur Onyxia) :
    uv run python src/benchmark.py
Essai sur disque :
    uv run python src/benchmark.py --bronze-root data/bronze --silver-root data/silver
"""

from __future__ import annotations

import argparse
import os
import statistics
import time

import duckdb

PREFIX = "bigdata_project"

# Pour chaque format : les notes valides (1 à 10) et les couples (animé, genre)
SOURCES = {
    "CSV (bronze)": {
        "files": ["anime.csv", "rating_sample.csv"],
        "ratings": "(SELECT user_id, anime_id, rating FROM read_csv('{bronze}/rating_sample.csv') "
                   "WHERE rating BETWEEN 1 AND 10)",
        "genres": "(SELECT DISTINCT anime_id, trim(g) AS genre FROM (SELECT anime_id, "
                  "unnest(string_split(genre, ',')) AS g FROM read_csv('{bronze}/anime.csv') "
                  "WHERE genre IS NOT NULL) WHERE trim(g) <> '')",
    },
    "Parquet (silver)": {
        "files": ["anime.parquet", "anime_genres.parquet", "ratings.parquet"],
        "ratings": "(SELECT user_id, anime_id, rating FROM read_parquet('{silver}/ratings.parquet') "
                   "WHERE rating IS NOT NULL)",
        "genres": "read_parquet('{silver}/anime_genres.parquet')",
    },
}

QUERIES = {
    "Q1 comptage + moyenne": "SELECT count(*), avg(rating) FROM {ratings}",
    "Q2 top 10 animés (>= 50 notes)": "SELECT anime_id, avg(rating) AS note, count(*) AS n FROM {ratings} "
                                       "GROUP BY anime_id HAVING count(*) >= 50 ORDER BY note DESC, anime_id LIMIT 10",
    "Q3 note moyenne par genre (gold)": "SELECT g.genre, count(*) AS n, avg(r.rating) AS note FROM {genres} g "
                                         "JOIN {ratings} r USING (anime_id) GROUP BY g.genre ORDER BY note DESC, g.genre",
}


def connect(on_s3: bool) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    if on_s3:
        endpoint = os.environ.get("AWS_S3_ENDPOINT", "s3.seaweedfs.adm.adaltas.cloud").removeprefix("https://")
        region = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
        con.execute(f"""CREATE SECRET s3_bench (TYPE s3, PROVIDER credential_chain, CHAIN 'config',
                        PROFILE 'default', ENDPOINT '{endpoint}', URL_STYLE 'path', REGION '{region}')""")
    return con


def measure(sql: str, on_s3: bool, runs: int) -> tuple[float, list]:
    times, result = [], None
    for _ in range(runs):
        con = connect(on_s3)
        start = time.perf_counter()
        result = con.execute(sql).fetchall()
        times.append(time.perf_counter() - start)
        con.close()
    return statistics.median(times), result


def same(a: list, b: list) -> bool:
    if len(a) != len(b):
        return False
    for row_a, row_b in zip(a, b):
        for x, y in zip(row_a, row_b):
            if isinstance(x, float) or isinstance(y, float):
                if abs(x - y) > 1e-9:
                    return False
            elif x != y:
                return False
    return True


def sizes(on_s3: bool, roots: dict[str, str]) -> dict[str, int]:
    """Taille totale des fichiers lus par chaque format."""
    out = {}
    for fmt, src in SOURCES.items():
        root = roots["bronze"] if fmt.startswith("CSV") else roots["silver"]
        if on_s3:
            import boto3

            endpoint = os.environ.get("AWS_S3_ENDPOINT", "")
            if endpoint and not endpoint.startswith("http"):
                endpoint = f"https://{endpoint}"
            s3 = boto3.client("s3", endpoint_url=endpoint or None)
            bucket, prefix = root.removeprefix("s3://").split("/", 1)
            out[fmt] = sum(s3.head_object(Bucket=bucket, Key=f"{prefix}/{f}")["ContentLength"] for f in src["files"])
        else:
            out[fmt] = sum(os.path.getsize(os.path.join(root, f)) for f in src["files"])
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bucket", default=os.environ.get("S3_BUCKET"), help="bucket S3 (défaut : $S3_BUCKET)")
    p.add_argument("--bronze-root", help="dossier local des CSV bruts (au lieu de S3)")
    p.add_argument("--silver-root", help="dossier local des fichiers Parquet (au lieu de S3)")
    p.add_argument("--runs", type=int, default=5, help="nombre d'essais par mesure (médiane)")
    a = p.parse_args()

    on_s3 = not (a.bronze_root and a.silver_root)
    if on_s3 and not a.bucket:
        raise SystemExit("bucket inconnu : définir S3_BUCKET ou passer --bucket")
    roots = {
        "bronze": a.bronze_root or f"s3://{a.bucket}/{PREFIX}/bronze",
        "silver": a.silver_root or f"s3://{a.bucket}/{PREFIX}/silver",
    }
    print(f"sources : {roots['bronze']} (CSV) et {roots['silver']} (Parquet), médiane de {a.runs} essais\n")

    size = sizes(on_s3, roots)
    csv_fmt, pq_fmt = list(SOURCES)
    print(f"{'stockage (couche entière)':<34} {size[csv_fmt] / 1e6:>9.2f} Mo  {size[pq_fmt] / 1e6:>9.2f} Mo  "
          f"{size[csv_fmt] / size[pq_fmt]:>5.1f}x plus petit")
    print(f"{'requête':<34} {'CSV':>12}  {'Parquet':>12}  {'gain':>6}  résultats")
    all_same = True
    for name, query in QUERIES.items():
        t, res = {}, {}
        for fmt, src in SOURCES.items():
            sql = query.format(ratings=src["ratings"].format(**roots), genres=src["genres"].format(**roots))
            t[fmt], res[fmt] = measure(sql, on_s3, a.runs)
        ok = same(res[csv_fmt], res[pq_fmt])
        all_same &= ok
        print(f"{name:<34} {t[csv_fmt] * 1000:>9.0f} ms  {t[pq_fmt] * 1000:>9.0f} ms  "
              f"{t[csv_fmt] / t[pq_fmt]:>5.1f}x  {'identiques' if ok else 'DIFFÉRENTS'}")
    if not all_same:
        raise SystemExit("ÉCHEC : les deux formats ne donnent pas le même résultat")


if __name__ == "__main__":
    main()
