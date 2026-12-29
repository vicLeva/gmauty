"""Bouton « Télécharger » : enregistre et renomme les pièces jointes des nouveaux mails.

Les mails déjà traités sont notés dans gmauty_mails_traites.txt, dans le dossier
d'arrivée, à côté du journal : les PC qui enregistrent dans le même dossier
OneDrive partagent donc cette liste. Les fichiers créés par Gmauty commencent tous par « gmauty ».
"""

from __future__ import annotations

import csv
import email
import email.policy
import imaplib
from datetime import datetime
from pathlib import Path

from . import gmail
from .mails import attachments, decode_subject, mail_date, sender_name
from .nommage import build_name, unique_path
from .reglages import ConfigError, connect, load_config, mailbox_name
from .traces import logger

DONE_NAME = "gmauty_mails_traites.txt"
JOURNAL_NAME = "gmauty_journal_telechargements.csv"
ESSAI_MAX = 100  # en mode essai, seuls les mails les plus récents sont regardés
JOURNAL_FIELDS = ["traite_le", "date_mail", "expediteur", "objet", "nom_origine", "nouveau_nom", "chemin"]


def read_ids(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:  # pas encore de liste
        return set()
    return {line.strip() for line in text.splitlines() if line.strip()}


def mark_done(path: Path, ident: str) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(ident + "\n")


def write_journal(path: Path, rows: list[dict]) -> None:
    new_file = not path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS, delimiter=";")
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def process(config: dict, imap: imaplib.IMAP4_SSL, program_dir: Path, essai: bool, log=print) -> None:
    label, name = config["libelle_gmail"], mailbox_name(config)
    out_dir = Path(config["dossier_destination"]).expanduser()
    done_path = out_dir / DONE_NAME
    if not essai:
        out_dir.mkdir(parents=True, exist_ok=True)

    if not gmail.open_label(imap, label):
        raise ConfigError(f"{name[0].upper() + name[1:]} est introuvable dans Gmail.")
    all_uids = gmail.search_with_attachments(imap)

    done = read_ids(done_path)

    ids = gmail.mail_ids(imap, all_uids)
    todo = [(uid, ids[uid]) for uid in all_uids if ids[uid] not in done]
    log(f"{len(all_uids)} mail(s) avec pièce jointe dans {name}, dont {len(todo)} nouveau(x).")
    logger.info("%s : %d mail(s) avec pièce jointe, %d nouveau(x)%s", label, len(all_uids), len(todo),
                " (essai)" if essai else "")

    if essai and len(todo) > ESSAI_MAX:
        log(f"Mode essai : seuls les {ESSAI_MAX} plus récents sont regardés.")
    shown = todo[-ESSAI_MAX:] if essai else todo
    journal = out_dir / JOURNAL_NAME
    n_mails, n_files = 0, 0
    for uid, ident in shown:
        raw = gmail.fetch_message(imap, uid)
        if raw is None:
            log(f"  ! mail {uid.decode()} illisible, ignoré")
            logger.warning("mail %s illisible", uid.decode())
            continue
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        files, skipped = attachments(msg, config["ignorer_images_integrees"])
        subject, date = decode_subject(msg), mail_date(msg)
        log(f"\n« {subject or '(sans objet)'} » de {sender_name(msg)}")
        for name in skipped:
            log(f"  {name} : ignoré (logo ou image affichée dans le texte du mail)")

        saved_ok, rows = True, []
        for original, content in files:
            target = unique_path(out_dir, build_name(config["ordre_nom"], msg, original))
            log(f"  {original}  ->  {target.name}")
            if not essai:
                try:
                    target.write_bytes(content)
                except OSError as exc:
                    log(f"    ! échec de l'enregistrement : {exc}")
                    logger.warning("échec de l'enregistrement : %s", exc)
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
        if rows and not essai:  # journal écrit mail par mail : rien n'est perdu si le téléchargement s'arrête
            try:
                write_journal(journal, rows)
            except OSError:  # journal ouvert dans Excel ou verrouillé par OneDrive
                if journal.parent != program_dir:
                    log("Le journal habituel est ouvert ou verrouillé : écrit à côté du programme.")
                    logger.warning("journal verrouillé, écrit dans %s", program_dir)
                journal = program_dir / JOURNAL_NAME
                write_journal(journal, rows)
        if saved_ok and not essai:
            mark_done(done_path, ident)
        if files:
            n_mails += 1

    logger.info("%d pièce(s) jointe(s) de %d mail(s)%s", n_files, n_mails, " (essai)" if essai else " enregistrées")
    if essai:
        log(f"\nEssai terminé : {n_files} pièce(s) jointe(s) de {n_mails} mail(s) seraient enregistrées."
            "\nRien n'a été téléchargé.")
        if len(todo) > len(shown):
            log(f"{len(todo) - len(shown)} autre(s) mail(s) plus ancien(s) seraient aussi traités.")
    else:
        log(f"\nTerminé : {n_files} pièce(s) jointe(s) de {n_mails} mail(s) enregistrées dans {out_dir}")


def download(config_path: Path, essai: bool, log=print) -> None:
    """Connexion, puis traitement des nouveaux mails."""
    config = load_config(config_path)
    imap = connect(config)
    try:
        process(config, imap, config_path.parent, essai, log)
    finally:
        gmail.logout(imap)
