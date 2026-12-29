"""Nom des fichiers enregistrés : par exemple 2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf

Les parties sont séparées par « _ » et toujours présentes (une partie vide est remplacée par
« sans-objet », etc.) : le tri retrouve ainsi chaque partie d'après sa place dans le nom.
"""

from __future__ import annotations

import re
import unicodedata
from email.message import EmailMessage
from pathlib import Path

from .mails import decode_subject, mail_date, sender_name

# Parties possibles du nom, dans l'ordre par défaut (réglable dans les réglages avancés)
NAME_PARTS = {"date": "Date", "expediteur": "Expéditeur", "objet": "Objet", "original": "Nom d'origine"}
DEFAULT_ORDER = list(NAME_PARTS)

# Partie vide (mail sans objet, nom illisible…) : remplacée pour garder la place de chaque partie
PLACEHOLDERS = {"date": "sans-date", "expediteur": "sans-expediteur", "objet": "sans-objet", "original": "sans-nom"}

# Garde-fou par partie : Windows limite le chemin complet à 260 caractères, et les dossiers OneDrive
# sont déjà longs. Couper chaque partie, plutôt que le nom entier, garde toutes les parties.
MAX_PART_LENGTH = 40

# Parties où le tri peut chercher le nom d'un majeur (la date n'en contient jamais)
SEARCHABLE_PARTS = ["expediteur", "objet", "original"]

EXAMPLE = {"date": "2026-12-15", "expediteur": "Plomberie-Martin", "objet": "Facture-n4521", "original": "scan-0012"}


def slug(text: str, max_words: int | None = None) -> str:
    """Texte -> morceau de nom de fichier sûr (sans accents, sans caractères interdits)."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", text)
    if max_words:
        words = words[:max_words]
    return "-".join(words)


def clean_subject(subject: str) -> str:
    """Enlève les préfixes de réponse et de transfert (RE:, TR:, Fwd:…)."""
    return re.sub(r"^\s*((re|tr|fw|fwd|réf|ref)\s*:\s*)+", "", subject, flags=re.I).strip()


def clean_order(order) -> list[str]:
    """Ordre des parties lu dans gmauty_config.json : parties connues, sans doublon, au moins une."""
    result = []
    for part in order if isinstance(order, list) else []:
        if part in NAME_PARTS and part not in result:
            result.append(part)
    return result or list(DEFAULT_ORDER)


def join_parts(order: list[str], values: dict, ext: str) -> str:
    """Assemble les parties dans l'ordre choisi, chacune présente et de longueur limitée."""
    parts = [values.get(p, "")[:MAX_PART_LENGTH].strip("-") or PLACEHOLDERS[p] for p in order]
    name = "_".join(parts)
    return f"{name}.{ext.lower()}" if ext else name


def build_name(order: list[str], msg: EmailMessage, original: str) -> str:
    stem, dot, ext = original.rpartition(".")
    if not dot:
        stem, ext = original, ""
    date = mail_date(msg)
    values = {
        "date": date.strftime("%Y-%m-%d") if date else "",
        "expediteur": slug(sender_name(msg), max_words=3),
        "objet": slug(clean_subject(decode_subject(msg)), max_words=8),
        "original": slug(stem),
    }
    return join_parts(order, values, ext)


def example_name(order: list[str]) -> str:
    """Aperçu affiché dans les réglages avancés."""
    return join_parts(order, EXAMPLE, "pdf")


def unique_path(folder: Path, name: str) -> Path:
    path = folder / name
    stem, suffix = path.stem, path.suffix
    n = 2
    while path.exists():
        path = folder / f"{stem}_{n}{suffix}"
        n += 1
    return path
