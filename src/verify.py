"""Vérification indépendante du résultat gold (gold/genre_ratings.parquet).

Recalcule, en Python pur (module csv, sans dbt ni SQL), la note moyenne par genre directement depuis les
fichiers bruts de la couche bronze, puis compare chaque valeur avec la table produite par le pipeline.

Usage (depuis la racine du dépôt, sur Onyxia) :
    uv run python src/verify.py
Essai sur disque :
    uv run python src/verify.py --bronze-dir data/bronze --gold-file data/gold/genre_ratings.parquet
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

PREFIX = "bigdata_project"
MIN_NOTES = 1000  # même seuil que la variable dbt min_notes
TOLERANCE = 1e-9  # écart maximal accepté sur les moyennes (arrondis du calcul flottant)


def s3_client():
    import boto3

    endpoint = os.environ.get("AWS_S3_ENDPOINT", "")
    if endpoint and not endpoint.startswith("http"):
        endpoint = f"https://{endpoint}"
    return boto3.client("s3", endpoint_url=endpoint or None)


def fetch(bucket: str, key: str, dest: Path) -> Path:
    s3_client().download_file(bucket, key, str(dest))
    print(f"téléchargé : s3://{bucket}/{key}")
    return dest


def recompute(anime_csv: Path, rating_csv: Path) -> dict[str, dict]:
    """Recalcule les indicateurs par genre à partir des CSV bruts."""
    genres_of: dict[int, set[str]] = {}
    mal_rating: dict[int, float | None] = {}
    with anime_csv.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            anime_id = int(row["anime_id"])
            # « Comedy, Sci-Fi, Shounen, Shounen » : un set supprime les doublons
            genres = {g.strip() for g in (row["genre"] or "").split(",") if g.strip()}
            if genres:
                genres_of[anime_id] = genres
            mal_rating[anime_id] = float(row["rating"]) if row["rating"] else None

    # Une note par (utilisateur, animé) ; -1 = vu mais pas noté, ignoré
    notes: dict[tuple[int, int], int] = {}
    with rating_csv.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rating = int(row["rating"])
            if not 1 <= rating <= 10:
                continue
            key = (int(row["user_id"]), int(row["anime_id"]))
            notes[key] = max(rating, notes.get(key, rating))

    stats: dict[str, dict] = defaultdict(lambda: {
        "nb_animes": 0, "mal": [], "animes_notes": set(), "users": set(), "somme": 0, "nb_notes": 0})
    for anime_id, genres in genres_of.items():
        for genre in genres:
            s = stats[genre]
            s["nb_animes"] += 1
            if mal_rating[anime_id] is not None:
                s["mal"].append(mal_rating[anime_id])
    for (user_id, anime_id), rating in notes.items():
        for genre in genres_of.get(anime_id, ()):
            s = stats[genre]
            s["animes_notes"].add(anime_id)
            s["users"].add(user_id)
            s["somme"] += rating
            s["nb_notes"] += 1

    result = {}
    for genre, s in stats.items():
        result[genre] = {
            "nb_animes": s["nb_animes"],
            "nb_animes_notes": len(s["animes_notes"]),
            "nb_notes": s["nb_notes"],
            "nb_utilisateurs": len(s["users"]),
            "note_moyenne": s["somme"] / s["nb_notes"] if s["nb_notes"] else None,
            "note_mal_moyenne": sum(s["mal"]) / len(s["mal"]) if s["mal"] else None,
        }
    # Classement « 1, 2, 2, 4 » des genres ayant assez de notes
    classes = sorted((g for g, r in result.items() if r["nb_notes"] >= MIN_NOTES),
                     key=lambda g: result[g]["note_moyenne"], reverse=True)
    for genre, r in result.items():
        r["rang"] = None
    for genre in classes:
        result[genre]["rang"] = 1 + sum(result[o]["note_moyenne"] > result[genre]["note_moyenne"] for o in classes)
    return result


def read_gold(path: Path) -> dict[str, dict]:
    import duckdb  # utilisé uniquement pour lire le fichier Parquet produit par le pipeline

    rel = duckdb.read_parquet(str(path))
    cols = rel.columns
    return {row[cols.index("genre")]: dict(zip(cols, row)) for row in rel.fetchall()}


def compare(expected: dict[str, dict], gold: dict[str, dict]) -> list[str]:
    errors = []
    for genre in sorted(set(expected) | set(gold)):
        if genre not in gold or genre not in expected:
            errors.append(f"{genre} : présent d'un seul côté")
            continue
        for col, value in expected[genre].items():
            other = gold[genre][col]
            if isinstance(value, float) and isinstance(other, float):
                ok = abs(value - other) <= TOLERANCE
            else:
                ok = value == other
            if not ok:
                errors.append(f"{genre}.{col} : recalculé {value!r} ≠ gold {other!r}")
    return errors


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bucket", default=os.environ.get("S3_BUCKET"), help="bucket S3 (défaut : $S3_BUCKET)")
    p.add_argument("--bronze-dir", type=Path, help="lire les CSV bruts sur disque au lieu de S3")
    p.add_argument("--gold-file", type=Path, help="lire la table gold sur disque au lieu de S3")
    a = p.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if a.bronze_dir:
            anime_csv, rating_csv = a.bronze_dir / "anime.csv", a.bronze_dir / "rating_sample.csv"
        else:
            if not a.bucket:
                sys.exit("bucket inconnu : définir S3_BUCKET ou passer --bucket")
            anime_csv = fetch(a.bucket, f"{PREFIX}/bronze/anime.csv", tmp / "anime.csv")
            rating_csv = fetch(a.bucket, f"{PREFIX}/bronze/rating_sample.csv", tmp / "rating_sample.csv")
        if a.gold_file:
            gold_file = a.gold_file
        else:
            if not a.bucket:
                sys.exit("bucket inconnu : définir S3_BUCKET ou passer --bucket")
            gold_file = fetch(a.bucket, f"{PREFIX}/gold/genre_ratings.parquet", tmp / "genre_ratings.parquet")

        expected = recompute(anime_csv, rating_csv)
        gold = read_gold(gold_file)

    print(f"\n{'rang':>4}  {'genre':<14} {'notes':>6}  {'recalculé':>9}  {'gold':>9}")
    top = sorted((g for g in expected if expected[g]["rang"]), key=lambda g: expected[g]["rang"])[:10]
    for genre in top:
        e, g = expected[genre], gold.get(genre, {})
        print(f"{e['rang']:>4}  {genre:<14} {e['nb_notes']:>6}  {e['note_moyenne']:>9.4f}  "
              f"{g.get('note_moyenne', float('nan')):>9.4f}")

    errors = compare(expected, gold)
    nb_values = sum(len(v) for v in expected.values())
    print(f"\n{len(expected)} genres, {nb_values} valeurs comparées (tolérance {TOLERANCE:g} sur les moyennes)")
    if errors:
        print(f"ÉCHEC : {len(errors)} écart(s)")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)
    print("OK : la table gold est identique au recalcul indépendant depuis la couche bronze")


if __name__ == "__main__":
    main()
