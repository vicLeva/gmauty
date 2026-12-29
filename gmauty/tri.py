"""Bouton « Trier » : range les fichiers du dossier d'arrivée dans le dossier de chaque majeur.

Les majeurs sont les sous-dossiers du « dossier des majeurs » dont le nom est un seul mot
en MAJUSCULES (DUPONT, MARTIN-DUPONT, BÉNARD). Un fichier est déplacé quand on trouve dans
son nom le nom d'un seul majeur ; sinon il reste dans le dossier d'arrivée : le tri ne devine jamais.
"""

from __future__ import annotations

import csv
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

from .nommage import unique_path
from .reglages import ConfigError, load_config
from .telechargement import OLD_DONE_NAME, OLD_JOURNAL_NAME
from .traces import logger

SORT_JOURNAL_NAME = "gmauty_journal_tri.csv"
SORT_JOURNAL_FIELDS = ["trie_le", "fichier", "majeur", "chemin"]

# Fichiers du dossier d'arrivée qui ne sont jamais triés (en plus de ceux de Gmauty : « gmauty… »)
NEVER_SORTED = {OLD_DONE_NAME, OLD_JOURNAL_NAME, "desktop.ini", "thumbs.db"}

# Un seul mot en majuscules, accents, tiret et apostrophe permis : DUPONT, MARTIN-DUPONT, D'ARC
PERSON_FOLDER = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")
GMAUTY_DATE = re.compile(r"\d{4}-\d{2}-\d{2}|sans-date")


def words(text: str) -> list[str]:
    """Mots en majuscules sans accents : « Bénard_Jean-Pierre » -> [BENARD, JEAN, PIERRE]."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.findall(r"[A-Z0-9]+", text.upper())


def person_folders(master: Path, arrival: Path) -> dict[str, Path]:
    """{nom du dossier : chemin} des majeurs ; le dossier d'arrivée en est exclu."""
    folders = {}
    for path in sorted(master.iterdir()):
        if (path.is_dir() and PERSON_FOLDER.fullmatch(path.name) and path.name == path.name.upper()
                and path.resolve() != arrival.resolve()):
            folders[path.name] = path
    return folders


def contains_person(text_words: list[str], person: str) -> bool:
    """Nom entier seulement (MARTIN ne trouve pas MARTINEZ). Un nom composé est trouvé
    écrit avec ou sans séparateur : MARTIN-DUPONT, Martin Dupont ou MARTINDUPONT."""
    name = words(person)
    if not name:
        return False
    n = len(name)
    if any(text_words[i:i + n] == name for i in range(len(text_words) - n + 1)):
        return True
    return n > 1 and "".join(name) in text_words


def searched_text(stem: str, order: list[str], parts: list[str]) -> list[str]:
    """Morceaux du nom de fichier où chercher.

    Nom donné par Gmauty : seulement les parties cochées, plus tout ce qui a été ajouté
    à la main après un « _ » (souvent le nom qui manquait). Autre fichier : tout le nom.
    """
    segments = stem.split("_")
    if len(segments) < len(order):
        return [stem]
    if "date" in order and not GMAUTY_DATE.fullmatch(segments[order.index("date")]):
        return [stem]
    kept = [seg for part, seg in zip(order, segments) if part in parts]
    return kept + segments[len(order):]


def matching_persons(filename: str, persons: dict[str, Path], order: list[str], parts: list[str]) -> list[str]:
    text_words = []
    for piece in searched_text(Path(filename).stem, order, parts):
        text_words += words(piece) + [""]  # "" : un nom ne peut pas chevaucher deux parties
    return [name for name in persons if contains_person(text_words, name)]


def write_sort_journal(path: Path, rows: list[dict]) -> None:
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=SORT_JOURNAL_FIELDS, delimiter=";")
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def files_to_sort(arrival: Path) -> list[Path]:
    """Fichiers posés dans le dossier d'arrivée, sans les fichiers de Gmauty (gmauty…),
    de Windows ni les fichiers temporaires d'Office (~$…)."""
    return sorted(p for p in arrival.iterdir()
                  if p.is_file() and p.name.lower() not in NEVER_SORTED
                  and not p.name.lower().startswith(("gmauty", "~$", ".")))


def sort_files(config: dict, program_dir: Path, essai: bool, log=print) -> None:
    arrival = Path(config["dossier_destination"]).expanduser()
    master_text = config.get("dossier_majeurs", "")
    if not master_text:
        raise ConfigError("Choisir le dossier des majeurs dans l'onglet Réglages.")
    master = Path(master_text).expanduser()
    if not master.is_dir():
        raise ConfigError(f"Le dossier des majeurs « {master} » est introuvable.")
    if not arrival.is_dir():
        raise ConfigError(f"Le dossier d'arrivée « {arrival} » est introuvable.")
    persons = person_folders(master, arrival)
    if not persons:
        raise ConfigError(f"Aucun dossier au nom en MAJUSCULES (ex. DUPONT) dans « {master} ».")

    files = files_to_sort(arrival)
    log(f"{len(files)} fichier(s) dans le dossier d'arrivée, {len(persons)} majeur(s).")
    logger.info("Tri : %d fichier(s), %d majeur(s)%s", len(files), len(persons), " (essai)" if essai else "")

    rows, left = [], []
    for path in files:
        found = matching_persons(path.name, persons, config["ordre_nom"], config["tri_parties"])
        if len(found) != 1:
            left.append((path.name, "aucun majeur trouvé" if not found else "plusieurs : " + ", ".join(found)))
            continue
        target = unique_path(persons[found[0]], path.name)
        if not essai:
            try:
                shutil.move(str(path), str(target))
            except OSError as exc:  # fichier ouvert, ou en cours de synchronisation OneDrive
                left.append((path.name, f"impossible de le déplacer ({exc.strerror or exc})"))
                logger.warning("tri : impossible de déplacer un fichier : %s", exc)
                continue
        log(f"  {path.name}  ->  {found[0]}" + (f" (sous le nom {target.name})" if target.name != path.name else ""))
        rows.append({"trie_le": datetime.now().strftime("%Y-%m-%d %H:%M"), "fichier": path.name,
                     "majeur": found[0], "chemin": str(target)})

    if left:
        log("\nRestent dans le dossier d'arrivée (à trier à la main) :")
        for name, reason in left:
            log(f"  {name} : {reason}")

    if rows and not essai:
        try:
            write_sort_journal(arrival / SORT_JOURNAL_NAME, rows)
        except OSError:  # journal ouvert dans Excel ou verrouillé par OneDrive
            write_sort_journal(program_dir / SORT_JOURNAL_NAME, rows)
            log("Le journal du tri était ouvert ou verrouillé : écrit à côté du programme.")

    logger.info("Tri : %d fichier(s) %s, %d restent", len(rows), "à déplacer (essai)" if essai else "déplacés", len(left))
    verb = "seraient rangés" if essai else "rangés"
    log(f"\n{'Essai terminé' if essai else 'Terminé'} : {len(rows)} fichier(s) {verb}, {len(left)} à trier à la main."
        + ("\nRien n'a été déplacé." if essai else ""))


def sort_arrival(config_path: Path, essai: bool, log=print) -> None:
    sort_files(load_config(config_path), config_path.parent, essai, log)
