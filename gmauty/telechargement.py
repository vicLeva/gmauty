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
from .reglages import ConfigError, connect, load_config
from .traces import logger

DONE_NAME = "gmauty_mails_traites.txt"
JOURNAL_NAME = "gmauty_journal_telechargements.csv"
# Noms jusqu'à la v1.4 : l'ancienne liste est toujours lue, pour ne rien retélécharger
OLD_DONE_NAME = "mails_deja_traites.txt"
OLD_JOURNAL_NAME = "journal_pieces_jointes.csv"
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
    label = config["libelle_gmail"]
    out_dir = Path(config["dossier_destination"]).expanduser()
    done_path = out_dir / DONE_NAME
    if not essai:
        out_dir.mkdir(parents=True, exist_ok=True)

    if not gmail.open_label(imap, label):
        raise ConfigError(f"Le libellé « {label} » est introuvable dans Gmail.")
    all_uids = gmail.search_with_attachments(imap)

    # Anciennes listes, recopiées dans la nouvelle :
    # - v1.3 et v1.4 : ancien nom, dans le dossier d'arrivée. Elle y reste : un autre PC
    #   pas encore mis à jour s'en sert encore. Elle pourra être supprimée ensuite.
    # - jusqu'à la v1.2 : à côté du programme, propre à ce PC, donc supprimée une fois recopiée.
    shared_old = out_dir / OLD_DONE_NAME
    local_old = program_dir / OLD_DONE_NAME
    saved = read_ids(done_path)
    done = saved | read_ids(shared_old) | read_ids(local_old)
    if not essai:
        if done != saved:
            done_path.write_text("".join(i + "\n" for i in sorted(done)), encoding="utf-8")
        if local_old.exists() and local_old.resolve() != shared_old.resolve():
            local_old.unlink()

    ids = gmail.mail_ids(imap, all_uids)
    todo = [(uid, ids[uid]) for uid in all_uids if ids[uid] not in done]
    log(f"{len(all_uids)} mail(s) avec pièce jointe dans « {label} », dont {len(todo)} nouveau(x).")
    logger.info("%s : %d mail(s) avec pièce jointe, %d nouveau(x)%s", label, len(all_uids), len(todo),
                " (essai)" if essai else "")

    rows, n_mails, n_files = [], 0, 0
    for uid, ident in todo:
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

        saved_ok = True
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
        if saved_ok and not essai:
            mark_done(done_path, ident)
        if files:
            n_mails += 1

    if rows and not essai:
        journal = out_dir / JOURNAL_NAME
        try:
            write_journal(journal, rows)
        except OSError:  # journal ouvert dans Excel ou verrouillé par OneDrive
            write_journal(program_dir / JOURNAL_NAME, rows)
            log("Le journal habituel était ouvert ou verrouillé : écrit à côté du programme.")
            logger.warning("journal verrouillé, écrit dans %s", program_dir)

    logger.info("%d pièce(s) jointe(s) de %d mail(s)%s", n_files, n_mails, " (essai)" if essai else " enregistrées")
    if essai:
        log(f"\nEssai terminé : {n_files} pièce(s) jointe(s) de {n_mails} mail(s) seraient enregistrées."
            "\nRien n'a été téléchargé.")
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
