"""Réglages : gmauty_config.json (à côté du programme) et mot de passe d'application.

Le mot de passe est gardé dans le gestionnaire d'identifiants de Windows, jamais dans un fichier.
"""

from __future__ import annotations

import imaplib
import json
import re
import sys
from pathlib import Path

from . import gmail
from .traces import logger
from .nommage import DEFAULT_ORDER, SEARCHABLE_PARTS, clean_order

try:
    import keyring
except ImportError:  # sans keyring, le mot de passe n'est pas mémorisé
    keyring = None

KEYRING_SERVICE = "gmauty"
DEFAULT_LABEL = "0-Auto"

# Les trois réglages principaux
MAIN_KEYS = {
    "adresse_gmail": "adresse Gmail à lire",
    "libelle_gmail": "libellé Gmail des mails à traiter",
    "dossier_destination": "dossier d'arrivée des pièces jointes",
}

# Réglages facultatifs et leurs valeurs par défaut
ADVANCED_DEFAULTS = {
    "dossier_majeurs": "",  # pour le tri ; vide : pas de tri
    "ordre_nom": list(DEFAULT_ORDER),
    "ignorer_images_integrees": True,
    # parties du nom où le tri cherche le majeur ; pas l'expéditeur : il peut porter le nom d'un majeur
    "tri_parties": ["objet", "original"],
}

# La boîte de réception est un libellé comme les autres pour Gmail, appelé INBOX ;
# la fenêtre l'affiche sous son nom français.
INBOX = "INBOX"
INBOX_NAME = "Boîte de réception"


def label_from_field(text: str) -> str:
    """Libellé tapé ou choisi dans la fenêtre -> nom Gmail."""
    text = text.strip()
    return INBOX if text.lower() in {INBOX.lower(), INBOX_NAME.lower(), "boite de reception"} else text


def label_for_field(label: str) -> str:
    """Nom Gmail -> texte affiché dans la fenêtre."""
    return INBOX_NAME if label.upper() == INBOX else label


def mailbox_name(config: dict) -> str:
    label = config["libelle_gmail"]
    return "la boîte de réception" if label.upper() == INBOX else f"« {label} »"


class ConfigError(Exception):
    """Problème de réglage, expliqué à l'utilisateur."""


class LabelError(ConfigError):
    """Libellé introuvable ; « labels » liste les libellés existants."""

    def __init__(self, label: str, labels: list[str]):
        message = f"Le libellé « {label} » n'existe pas dans Gmail (attention aux majuscules)."
        if labels:
            message += "\nLibellés existants : " + ", ".join(labels)
        super().__init__(message)
        self.labels = labels


# ---------------------------------------------------------------- gmauty_config.json

def app_dir() -> Path:
    """Dossier du programme (celui de l'exe une fois empaqueté, sinon la racine du dépôt)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


CONFIG_NAME = "gmauty_config.json"


def config_path() -> Path:
    return app_dir() / CONFIG_NAME


def default_destination() -> Path:
    return Path.home() / "Documents" / "Pieces jointes Gmail"


def read_config_file(path: Path) -> dict:
    """Lit gmauty_config.json tel quel (sans vérifier les réglages)."""
    text = path.read_text(encoding="utf-8-sig")  # accepte un fichier enregistré avec BOM (Bloc-notes)
    # Chemin Windows collé tel quel (C:\Users\...) : chaque « \ » est pris pour une vraie barre.
    # Sans cela, « C:\temp\new » serait lu avec une tabulation et un retour à la ligne.
    text = re.sub(r"\\\\|\\", r"\\\\", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Le fichier {path} est mal écrit (ligne {exc.lineno}).")
    if not isinstance(data, dict):
        raise ConfigError(f"Le fichier {path} est mal écrit.")
    return data


def normalize_path(text: str) -> str:
    text = text.strip().strip('"').strip()  # « Copier en tant que chemin » ajoute des guillemets
    if text.startswith("\\") and not text.startswith("\\\\"):
        text = "\\" + text  # chemin réseau \\serveur\partage dont une barre a été perdue
    return text


def with_defaults(data: dict) -> dict:
    """Réglages lus + valeurs par défaut des réglages avancés absents ou invalides."""
    config = dict(ADVANCED_DEFAULTS)
    config.update(data)
    config["ordre_nom"] = clean_order(config["ordre_nom"])
    config["ignorer_images_integrees"] = bool(config["ignorer_images_integrees"])
    parts = config["tri_parties"] if isinstance(config["tri_parties"], list) else SEARCHABLE_PARTS
    config["tri_parties"] = [p for p in SEARCHABLE_PARTS if p in parts]
    config["dossier_majeurs"] = normalize_path(str(config["dossier_majeurs"] or ""))
    return config


def load_config(path: Path) -> dict:
    """Réglages complets et vérifiés ; ConfigError s'il manque quelque chose."""
    if not path.exists():
        raise ConfigError("Aucun réglage enregistré pour l'instant.")
    config = with_defaults(read_config_file(path))
    missing = [desc for k, desc in MAIN_KEYS.items() if not str(config.get(k) or "").strip()]
    if missing:
        raise ConfigError(f"Réglage(s) manquant(s) dans {path} : " + ", ".join(missing) + ".")
    for k in MAIN_KEYS:
        config[k] = str(config[k]).strip()
    config["dossier_destination"] = normalize_path(config["dossier_destination"])
    if "@" not in config["adresse_gmail"]:
        raise ConfigError(f"L'adresse « {config['adresse_gmail']} » n'est pas une adresse mail.")
    return config


def save_config(path: Path, config: dict) -> None:
    data = {k: config[k] for k in list(MAIN_KEYS) + list(ADVANCED_DEFAULTS)}
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------------------------------------------------------------- mot de passe

def stored_password(address: str) -> str | None:
    if keyring is None:
        return None
    try:
        return keyring.get_password(KEYRING_SERVICE, address)
    except Exception:
        return None


def save_password(address: str, password: str) -> None:
    if keyring is not None:
        try:
            keyring.set_password(KEYRING_SERVICE, address, password)
        except Exception:
            pass  # connect() signalera qu'aucun mot de passe n'est enregistré


def connect(config: dict) -> imaplib.IMAP4_SSL:
    """Connexion avec le mot de passe enregistré ; ConfigError si absent ou refusé."""
    password = stored_password(config["adresse_gmail"])
    if not password:
        raise ConfigError("Aucun mot de passe enregistré : le saisir dans l'onglet Réglages.")
    try:
        return gmail.try_login(config["adresse_gmail"], password)
    except gmail.LoginRefused as exc:
        raise ConfigError("Gmail refuse le mot de passe enregistré (supprimé ou modifié ?)."
                          f" En saisir un nouveau dans l'onglet Réglages.\nRéponse de Gmail : {exc}")


def fetch_labels(config_path: Path) -> list[str]:
    """Libellés Gmail de l'utilisateur, pour la liste de l'onglet Réglages ; [] en cas de problème."""
    try:
        imap = connect(load_config(config_path))
    except Exception:  # pas encore réglé, hors ligne… : la liste reste vide, sans message
        return []
    try:
        return [INBOX_NAME] + gmail.user_labels(imap)
    finally:
        gmail.logout(imap)


# ---------------------------------------------------------------- bouton « Enregistrer »

def check_settings(config_path: Path, address: str, password: str, label: str, dest: str,
                   order: list[str] | None = None, skip_embedded_images: bool = True,
                   persons_dir: str = "", sort_parts: list[str] | None = None) -> dict:
    """Vérifie les réglages auprès de Gmail, puis les enregistre (gmauty_config.json + mot de passe).
    Mot de passe vide : on garde celui déjà enregistré pour cette adresse."""
    persons_dir = normalize_path(persons_dir)
    address, label, dest = address.strip(), label_from_field(label), normalize_path(dest)
    # Sans aucun espace, même invisible (le copier-coller depuis la page de Google peut en laisser)
    password = "".join(password.split()) or stored_password(address) or ""
    if "@" not in address:
        raise ConfigError("L'adresse Gmail n'est pas une adresse mail.")
    if not password:
        raise ConfigError(f"Entrer le mot de passe d'application (16 lettres), à créer sur {gmail.APP_PASSWORD_URL}")
    if not label:
        raise ConfigError("Indiquer le libellé Gmail des mails à traiter.")
    if not dest:
        raise ConfigError("Choisir le dossier d'arrivée des pièces jointes.")
    # Pas créé s'il manque : une faute de frappe donnerait un dossier vide
    if persons_dir and not Path(persons_dir).expanduser().is_dir():
        raise ConfigError(f"Le dossier des majeurs « {persons_dir} » est introuvable.")

    try:
        imap = gmail.try_login(address, password)
    except gmail.LoginRefused as exc:
        raise ConfigError("Mot de passe refusé par Gmail. Il faut le mot de passe d'application"
                          f" (16 lettres), pas le mot de passe Gmail habituel.\nRéponse de Gmail : {exc}")
    try:
        if not gmail.open_label(imap, label):
            raise LabelError(label, [INBOX_NAME] + gmail.user_labels(imap))
    finally:
        gmail.logout(imap)

    try:
        Path(dest).expanduser().mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ConfigError(f"Impossible d'utiliser le dossier « {dest} » : {exc}")

    config = with_defaults({
        "adresse_gmail": address, "libelle_gmail": label, "dossier_destination": dest,
        "ordre_nom": order if order is not None else ADVANCED_DEFAULTS["ordre_nom"],
        "ignorer_images_integrees": skip_embedded_images,
        "dossier_majeurs": persons_dir,
        "tri_parties": sort_parts if sort_parts is not None else ADVANCED_DEFAULTS["tri_parties"],
    })
    save_config(config_path, config)
    save_password(address, password)  # seulement une fois accepté par Gmail
    logger.info("Réglages enregistrés : boîte %s, arrivée %s, majeurs %s, nom %s, images intégrées ignorées : %s,"
                " tri dans %s", label, dest, persons_dir or "-", config["ordre_nom"],
                config["ignorer_images_integrees"], config["tri_parties"])
    return config
