"""Gmauty : télécharge et renomme automatiquement les pièces jointes Gmail.

Pour chaque mail d'un libellé Gmail (par exemple « 0-Auto ») qui a une pièce jointe :
  1. télécharge chaque pièce jointe dans le dossier de destination ;
  2. lui donne un nom tiré du mail : date_expéditeur_objet_nom-d'origine ;
  3. note tout dans journal_pieces_jointes.csv (dans le dossier de destination).

Gmail n'est jamais modifié : les mails restent dans leur libellé, non lus s'ils
l'étaient. Les mails déjà traités sont notés dans mails_deja_traites.txt, à côté
du journal, et ignorés aux lancements suivants. Si plusieurs PC enregistrent dans
le même dossier OneDrive, ils partagent donc cette liste.

Au premier lancement, le programme demande l'adresse Gmail, le libellé et le
dossier de destination, puis les enregistre dans config.json (à côté du programme).
Le mot de passe d'application Gmail est gardé dans le gestionnaire
d'identifiants de Windows, jamais dans un fichier.

Options :
  --essai        montre ce qui serait fait, sans rien télécharger
  --configurer   repose les questions de configuration
  --config CHEMIN  autre fichier de configuration
"""

from __future__ import annotations

import argparse
import base64
import csv
import email
import email.policy
import email.utils
import getpass
import imaplib
import json
import re
import sys
import unicodedata
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from html import unescape
from pathlib import Path

try:
    import keyring
except ImportError:  # sans keyring, le mot de passe est redemandé à chaque lancement
    keyring = None

KEYRING_SERVICE = "gmauty"
APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"

# Remplacé par le tag (ex. "v1.3.0") lors de la construction de l'exe par GitHub Actions
VERSION = "dev"
RELEASES_API = "https://api.github.com/repos/vicLeva/gmauty/releases/latest"
RELEASES_PAGE = "https://github.com/vicLeva/gmauty/releases/latest"

# Les trois réglages demandés au premier lancement
MAIN_KEYS = {
    "adresse_gmail": "adresse Gmail à lire",
    "libelle_gmail": "libellé Gmail des mails à traiter",
    "dossier_destination": "dossier où enregistrer les pièces jointes",
}
DEFAULT_LABEL = "0-Auto"

# Réglages avancés : valeurs par défaut, modifiables en les ajoutant à config.json
ADVANCED_DEFAULTS = {
    "serveur_imap": "imap.gmail.com",
    "modele_nom": "{date}_{expediteur}_{objet}_{original}",
    "longueur_max_nom": 120,
    "ignorer_images_integrees": True,
    "regles": [],
}


class ConfigError(Exception):
    pass


# ---------------------------------------------------------------- configuration

def app_dir() -> Path:
    """Dossier du programme (celui de l'exe une fois empaqueté)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_destination() -> Path:
    return Path.home() / "Documents" / "Pieces jointes Gmail"


def read_config_file(path: Path) -> dict:
    """Lit config.json tel quel (sans vérifier les réglages)."""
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


def load_config(path: Path) -> dict:
    """Réglages complets et vérifiés ; ConfigError s'il manque quelque chose."""
    if not path.exists():
        raise ConfigError("Aucun réglage enregistré pour l'instant.")
    config = dict(ADVANCED_DEFAULTS)
    config.update(read_config_file(path))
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
    """Enregistre les trois réglages principaux, plus les réglages avancés modifiés à la main."""
    data = {k: config[k] for k in MAIN_KEYS}
    data.update({k: v for k, v in config.items() if k in ADVANCED_DEFAULTS and v != ADVANCED_DEFAULTS[k]})
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def ask(question: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        answer = input(f"{question}{suffix} : ").strip()
        if answer:
            return answer
        if default:
            return default


def setup(config_path: Path, previous: dict) -> tuple[dict, imaplib.IMAP4_SSL]:
    """Questions de configuration ; vérifie chaque réponse auprès de Gmail avant d'enregistrer."""
    config = dict(ADVANCED_DEFAULTS)
    config.update(previous)
    print("\n=== Configuration ===")
    print("Appuyer sur Entrée garde la valeur proposée entre crochets.\n")

    # 1. adresse + mot de passe (vérifiés en se connectant)
    while True:
        address = ask("1/3  Adresse Gmail", previous.get("adresse_gmail", ""))
        if "@" in address:
            break
        print("     Ce n'est pas une adresse mail.")
    imap = login(config["serveur_imap"], address)
    if imap is None:
        raise ConfigError(f"Connexion impossible. Créer un mot de passe d'application sur {APP_PASSWORD_URL}"
                          " puis relancer le programme.")
    config["adresse_gmail"] = address

    # 2. libellé (vérifié dans Gmail)
    print()
    while True:
        label = ask("2/3  Libellé Gmail des mails à traiter", previous.get("libelle_gmail", DEFAULT_LABEL))
        typ, _ = imap.select(quote_mailbox(label), readonly=True)
        if typ == "OK":
            break
        print(f"     Le libellé « {label} » n'existe pas dans Gmail (attention aux majuscules).")
        names = user_labels(imap)
        if names:
            print("     Libellés existants : " + ", ".join(names))
    config["libelle_gmail"] = label

    # 3. dossier de destination (créé s'il n'existe pas)
    print()
    while True:
        dest = normalize_path(ask("3/3  Dossier où enregistrer les pièces jointes",
                                  previous.get("dossier_destination", str(default_destination()))))
        try:
            Path(dest).expanduser().mkdir(parents=True, exist_ok=True)
            break
        except OSError as exc:
            print(f"     Impossible d'utiliser ce dossier : {exc}")
    config["dossier_destination"] = dest

    save_config(config_path, config)
    print(f"\nRéglages enregistrés dans {config_path}")
    return config, imap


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
            print("(Mot de passe non mémorisé : il sera redemandé au prochain lancement.)")


def forget_password(address: str) -> None:
    if keyring is not None:
        try:
            keyring.delete_password(KEYRING_SERVICE, address)
        except Exception:
            pass


def ask_password(address: str) -> str:
    print(f"\n     Mot de passe d'application Gmail pour {address}")
    print(f"     (16 lettres, à créer sur {APP_PASSWORD_URL})")
    print("     Rien ne s'affiche pendant la saisie : c'est normal. Coller puis appuyer sur Entrée.")
    return getpass.getpass("     Mot de passe : ").replace(" ", "").strip()


def try_login(server: str, address: str, password: str) -> imaplib.IMAP4_SSL | None:
    """Nouvelle connexion à chaque essai : Gmail peut couper après un mot de passe refusé."""
    imap = imaplib.IMAP4_SSL(server)
    try:
        imap.login(address, password)
        return imap
    except imaplib.IMAP4.error:
        try:
            imap.shutdown()
        except Exception:
            pass
        return None


def login(server: str, address: str) -> imaplib.IMAP4_SSL | None:
    """Connexion ; le mot de passe n'est mémorisé dans Windows qu'une fois accepté par Gmail."""
    password = stored_password(address)
    if password:
        imap = try_login(server, address, password)
        if imap:
            return imap
        print("Le mot de passe mémorisé est refusé par Gmail : il faut le saisir à nouveau.")
        forget_password(address)
    for _ in range(3):
        password = ask_password(address)
        if not password:
            continue
        imap = try_login(server, address, password)
        if imap:
            save_password(address, password)
            return imap
        print("     Mot de passe refusé. Il faut le mot de passe d'application (16 lettres),"
              " pas le mot de passe Gmail habituel.")
    return None


# ---------------------------------------------------------------- lecture du mail

def decode_subject(msg: EmailMessage) -> str:
    return str(msg.get("Subject", "") or "").strip()


def sender_name(msg: EmailMessage) -> str:
    name, addr = email.utils.parseaddr(str(msg.get("From", "")))
    if name:
        return name
    return addr.split("@")[0] if addr else "inconnu"


def mail_date(msg: EmailMessage) -> datetime | None:
    try:
        return email.utils.parsedate_to_datetime(str(msg.get("Date")))
    except (TypeError, ValueError):
        return None


def body_text(msg: EmailMessage) -> str:
    """Texte du corps : la partie texte brut, sinon le HTML sans balises."""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, UnicodeDecodeError):
        content = part.get_payload(decode=True).decode("latin-1", errors="replace")
    if part.get_content_type() == "text/html":
        content = re.sub(r"(?is)<(script|style).*?</\1>", " ", content)
        content = re.sub(r"(?s)<[^>]+>", " ", content)
        content = unescape(content)
    return re.sub(r"\s+", " ", content).strip()


def attachments(msg: EmailMessage, skip_inline_images: bool) -> list[tuple[str, bytes]]:
    """Liste (nom d'origine, contenu) des pièces jointes du mail."""
    found = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not filename:
            continue
        if (skip_inline_images and part.get_content_disposition() != "attachment"
                and part.get_content_maintype() == "image"):
            continue  # logos et images de signature
        found.append((filename, part.get_payload(decode=True) or b""))
    return found


# ---------------------------------------------------------------- nommage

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


def apply_rules(rules: list[dict], subject: str, body: str) -> dict:
    """Chaque règle : {"champ": "ref", "motif": "facture n°\\s*(\\d+)", "chercher_dans": "objet|corps|tout"}."""
    fields = {}
    for rule in rules:
        where = rule.get("chercher_dans", "tout")
        haystacks = {"objet": [subject], "corps": [body]}.get(where, [subject, body])
        for text in haystacks:
            match = re.search(rule["motif"], text, flags=re.I)
            if match:
                fields[rule["champ"]] = match.group(1) if match.groups() else match.group(0)
                break
    return fields


def build_name(config: dict, msg: EmailMessage, original: str, body: str) -> str:
    stem, dot, ext = original.rpartition(".")
    if not dot:
        stem, ext = original, ""
    date = mail_date(msg)
    subject = clean_subject(decode_subject(msg))
    values = {
        "date": date.strftime("%Y-%m-%d") if date else "sans-date",
        "expediteur": slug(sender_name(msg), max_words=3),
        "objet": slug(subject, max_words=8),
        "original": slug(stem),
    }
    values.update({k: slug(v) for k, v in apply_rules(config.get("regles", []), subject, body).items()})

    # remplit le modèle ; un champ inconnu ou vide disparaît avec son séparateur
    pieces = []
    for token in re.split(r"(\{[a-z_]+\})", config["modele_nom"]):
        m = re.fullmatch(r"\{([a-z_]+)\}", token)
        pieces.append(values.get(m.group(1), "") if m else token)
    name = re.sub(r"_{2,}", "_", "".join(pieces)).strip("_-") or "piece-jointe"
    name = name[: config.get("longueur_max_nom", 120)].rstrip("_-")
    return f"{name}.{ext.lower()}" if ext else name


def unique_path(folder: Path, name: str) -> Path:
    path = folder / name
    stem, suffix = path.stem, path.suffix
    n = 2
    while path.exists():
        path = folder / f"{stem}_{n}{suffix}"
        n += 1
    return path


# ---------------------------------------------------------------- IMAP

def imap_utf7(name: str) -> str:
    """Encode un nom de libellé en UTF-7 modifié (RFC 3501), pour les accents."""
    out, buf = [], []

    def flush():
        if buf:
            b64 = base64.b64encode("".join(buf).encode("utf-16-be")).decode()
            out.append("&" + b64.rstrip("=").replace("/", ",") + "-")
            buf.clear()

    for ch in name:
        if 0x20 <= ord(ch) <= 0x7E:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    flush()
    return "".join(out)


def imap_utf7_decode(name: str) -> str:
    def repl(m: re.Match) -> str:
        chunk = m.group(1)
        if not chunk:
            return "&"
        b64 = chunk.replace(",", "/")
        return base64.b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-16-be")
    return re.sub(r"&([A-Za-z0-9+,]*)-", repl, name)


def quote_mailbox(name: str) -> str:
    name = imap_utf7(name)
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def user_labels(imap: imaplib.IMAP4_SSL) -> list[str]:
    """Libellés créés par l'utilisateur (sans les dossiers système de Gmail)."""
    typ, data = imap.list()
    if typ != "OK":
        return []
    names = []
    for line in data or []:
        if not isinstance(line, bytes):
            continue
        m = re.match(rb'\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)$', line)
        if not m or b"\\Noselect" in m.group("flags"):
            continue
        name = m.group("name").decode(errors="replace").strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        name = imap_utf7_decode(name)
        if name != "INBOX" and not name.startswith("[Gmail]"):
            names.append(name)
    return sorted(names, key=str.lower)


def mail_ids(imap: imaplib.IMAP4_SSL, uids: list[bytes], is_gmail: bool) -> dict[bytes, str]:
    """Identifiants de tous les mails, demandés par lots : le libellé grossit avec le temps
    (les mails y restent), un aller-retour par mail deviendrait lent."""
    ids: dict[bytes, str] = {}
    if is_gmail:
        for start in range(0, len(uids), 500):
            chunk = uids[start:start + 500]
            typ, data = imap.uid("FETCH", ",".join(u.decode() for u in chunk), "(X-GM-MSGID)")
            if typ != "OK":
                continue
            for item in data or []:
                line = item[0] if isinstance(item, tuple) else item
                if not isinstance(line, bytes):
                    continue
                gm = re.search(rb"X-GM-MSGID (\d+)", line)
                uid = re.search(rb"\bUID (\d+)", line)
                if gm and uid:
                    ids[uid.group(1)] = "gm:" + gm.group(1).decode()
    for uid in uids:  # mail absent de la réponse groupée : on le demande seul
        if uid not in ids:
            ids[uid] = mail_id(imap, uid, is_gmail)
    return ids


def mail_id(imap: imaplib.IMAP4_SSL, uid: bytes, is_gmail: bool) -> str:
    """Identifiant stable du mail, pour savoir s'il a déjà été traité."""
    if is_gmail:
        # identifiant Gmail : ne change pas, même si on change les libellés du mail
        typ, data = imap.uid("FETCH", uid, "(X-GM-MSGID)")
        if typ == "OK" and data and isinstance(data[0], bytes):
            match = re.search(rb"X-GM-MSGID (\d+)", data[0])
            if match:
                return "gm:" + match.group(1).decode()
    typ, data = imap.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
    if typ == "OK" and data and isinstance(data[0], tuple):
        value = data[0][1].decode(errors="replace").split(":", 1)[-1].strip()
        if value:
            return "mid:" + value
    return "uid:" + uid.decode()


DONE_NAME = "mails_deja_traites.txt"


def read_ids(path: Path) -> set[str]:
    """Mails déjà traités. La liste est dans le dossier de destination, à côté du journal :
    tous les PC qui enregistrent dans le même dossier OneDrive la partagent."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:  # pas encore de liste
        return set()
    return {line.strip() for line in text.splitlines() if line.strip()}


def mark_done(path: Path, ident: str) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(ident + "\n")


def search_with_attachments(imap: imaplib.IMAP4_SSL, is_gmail: bool) -> list[bytes]:
    if is_gmail:
        typ, data = imap.uid("SEARCH", "X-GM-RAW", '"has:attachment"')
    else:
        typ, data = imap.uid("SEARCH", None, "ALL")
    if typ != "OK":
        raise RuntimeError(f"Recherche impossible : {data}")
    return data[0].split() if data and data[0] else []


# ---------------------------------------------------------------- traitement

LOG_FIELDS = ["traite_le", "date_mail", "expediteur", "objet", "nom_origine", "nouveau_nom", "chemin"]


def write_log(path: Path, rows: list[dict]) -> None:
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS, delimiter=";")
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def process(config: dict, imap: imaplib.IMAP4_SSL, program_dir: Path, essai: bool) -> None:
    label = config["libelle_gmail"]
    out_dir = Path(config["dossier_destination"]).expanduser()
    done_path = out_dir / DONE_NAME  # à côté du journal : commun à tous les PC (OneDrive)
    is_gmail = "gmail" in config["serveur_imap"]
    if not essai:
        out_dir.mkdir(parents=True, exist_ok=True)

    typ, _ = imap.select(quote_mailbox(label), readonly=True)  # lecture seule : Gmail n'est pas modifié
    if typ != "OK":
        raise ConfigError(f"Le libellé « {label} » est introuvable dans Gmail.")

    all_uids = search_with_attachments(imap, is_gmail)
    # Jusqu'à la v1.2, la liste était à côté du programme : on la reprend une fois, puis on la supprime
    old_list = program_dir / DONE_NAME
    done = read_ids(done_path) | read_ids(old_list)
    if not essai and old_list.exists() and old_list.resolve() != done_path.resolve():
        done_path.write_text("".join(i + "\n" for i in sorted(done)), encoding="utf-8")
        old_list.unlink()
    ids = mail_ids(imap, all_uids, is_gmail)
    todo = [(uid, ids[uid]) for uid in all_uids if ids[uid] not in done]
    print(f"{len(all_uids)} mail(s) avec pièce jointe dans « {label} », dont {len(todo)} nouveau(x).")

    rows, n_mails, n_files = [], 0, 0
    for uid, ident in todo:
        typ, data = imap.uid("FETCH", uid, "(BODY.PEEK[])")  # PEEK : ne marque pas le mail comme lu
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            print(f"  ! mail {uid.decode()} illisible, ignoré")
            continue
        msg = email.message_from_bytes(data[0][1], policy=email.policy.default)
        files = attachments(msg, config.get("ignorer_images_integrees", True))
        if not files:  # seulement des images intégrées : rien à classer
            if not essai:
                mark_done(done_path, ident)
            continue
        subject, date, body = decode_subject(msg), mail_date(msg), body_text(msg)
        print(f"\n« {subject or '(sans objet)'} » de {sender_name(msg)}")

        saved_ok = True
        for original, content in files:
            target = unique_path(out_dir, build_name(config, msg, original, body))
            print(f"  {original}  ->  {target.name}")
            if not essai:
                try:
                    target.write_bytes(content)
                except OSError as exc:
                    print(f"    ! échec de l'enregistrement : {exc}")
                    saved_ok = False
                    continue
            n_files += 1
            rows.append({
                "traite_le": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "date_mail": date.strftime("%Y-%m-%d %H:%M") if date else "",
                "expediteur": str(msg.get("From", "")),
                "objet": subject,
                "nom_origine": original,
                "nouveau_nom": target.name,
                "chemin": str(target),
            })
        if saved_ok and not essai:
            mark_done(done_path, ident)
        n_mails += 1

    log_path = out_dir / "journal_pieces_jointes.csv"
    if rows and not essai:
        try:
            write_log(log_path, rows)
        except OSError:  # journal ouvert dans Excel ou verrouillé par OneDrive
            log_path = program_dir / "journal_pieces_jointes.csv"
            write_log(log_path, rows)
            print("Le journal habituel était ouvert ou verrouillé : écrit à côté du programme.")

    if essai:
        print(f"\nEssai terminé : {n_files} pièce(s) jointe(s) de {n_mails} mail(s) seraient enregistrées."
              "\nRien n'a été téléchargé.")
    else:
        print(f"\nTerminé : {n_files} pièce(s) jointe(s) de {n_mails} mail(s) enregistrées dans {out_dir}")


def version_numbers(tag: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", tag))


def check_update() -> None:
    """Signale une nouvelle version publiée sur GitHub ; silencieux si hors ligne."""
    if VERSION == "dev":  # lancé depuis les sources
        return
    try:
        request = urllib.request.Request(RELEASES_API, headers={"User-Agent": "gmauty"})
        with urllib.request.urlopen(request, timeout=3) as response:
            latest = json.load(response)["tag_name"]
    except Exception:
        return
    if version_numbers(latest) > version_numbers(VERSION):
        print(f"*** Nouvelle version disponible ({latest}) : {RELEASES_PAGE}")
        print("    Télécharger Gmauty.zip et l'extraire dans ce dossier (les réglages sont gardés).\n")


def run(args: argparse.Namespace) -> int:
    print(f"Gmauty {VERSION}")
    check_update()

    config_path = Path(args.config) if args.config else app_dir() / "config.json"

    first_setup = args.configurer
    config: dict = {}
    if not first_setup:
        try:
            config = load_config(config_path)
        except ConfigError as exc:
            print(exc)
            first_setup = True

    if first_setup:
        previous = {}
        if config_path.exists():
            try:
                previous = read_config_file(config_path)
            except ConfigError:
                pass
        config, imap = setup(config_path, previous)
        print("\nVoici ce que le programme ferait (essai, rien n'est téléchargé) :\n")
        essai = True
    else:
        print(f"Adresse : {config['adresse_gmail']}   Libellé : {config['libelle_gmail']}")
        print(f"Destination : {config['dossier_destination']}\n")
        imap = login(config["serveur_imap"], config["adresse_gmail"])
        if imap is None:
            print(f"\nConnexion impossible. Créer un mot de passe d'application sur {APP_PASSWORD_URL}"
                  " puis relancer le programme.")
            return 1
        essai = args.essai

    try:
        process(config, imap, config_path.parent, essai)
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    if first_setup:
        print("\nConfiguration terminée. Relancer le programme pour enregistrer les pièces jointes.")
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # jamais de plantage sur un caractère non affichable
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW("Gmauty")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Gmauty : classe les pièces jointes Gmail.")
    parser.add_argument("--essai", action="store_true", help="montrer ce qui serait fait, sans rien télécharger")
    parser.add_argument("--configurer", action="store_true", help="reposer les questions de configuration")
    parser.add_argument("--config", help="chemin d'un autre fichier config.json")
    parser.add_argument("--version", action="version", version=f"Gmauty {VERSION}")
    args = parser.parse_args()
    try:
        code = run(args)
    except ConfigError as exc:
        print(f"\n{exc}")
        code = 1
    except (KeyboardInterrupt, EOFError):
        print("\nInterrompu.")
        code = 1
    except Exception as exc:  # affiché plutôt qu'une fenêtre qui se ferme
        print(f"\nErreur : {exc}")
        code = 1
    if getattr(sys, "frozen", False):
        try:
            input("\nAppuyer sur Entrée pour fermer…")
        except EOFError:
            pass
    sys.exit(code)


if __name__ == "__main__":
    main()
