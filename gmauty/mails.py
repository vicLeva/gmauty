"""Lecture d'un mail : objet, expéditeur, date, texte et pièces jointes."""

from __future__ import annotations

import email.utils
import re
from datetime import datetime
from email.message import EmailMessage
from html import unescape

# Au-delà, une image affichée dans le texte du mail est gardée : ce n'est sans doute pas un logo
EMBEDDED_IMAGE_MAX_SIZE = 50_000  # octets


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


def part_text(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeDecodeError):
        return (part.get_payload(decode=True) or b"").decode("latin-1", errors="replace")


def body_text(msg: EmailMessage) -> str:
    """Texte du corps : la partie texte brut, sinon le HTML sans balises."""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part_text(part)
    if part.get_content_type() == "text/html":
        content = re.sub(r"(?is)<(script|style).*?</\1>", " ", content)
        content = re.sub(r"(?s)<[^>]+>", " ", content)
        content = unescape(content)
    return re.sub(r"\s+", " ", content).strip()


def html_source(msg: EmailMessage) -> str:
    """Code HTML du mail (toutes les parties), pour savoir quelles images il affiche."""
    return "\n".join(part_text(p) for p in msg.walk() if p.get_content_type() == "text/html")


def is_embedded_image(part: EmailMessage, data: bytes, html: str) -> bool:
    """Logo ou image de signature affiché dans le texte du mail.

    Pour ne jamais perdre une vraie pièce jointe, les trois conditions sont exigées :
      1. c'est une image ;
      2. le texte du mail l'affiche (référence « cid: » vers elle) ;
      3. elle est petite (une photo ou un scan dépasse largement la limite).
    Dans le doute, l'image est enregistrée.
    """
    if part.get_content_maintype() != "image":
        return False
    cid = str(part.get("Content-ID") or "").strip().strip("<>")
    if not cid or f"cid:{cid}".lower() not in html.lower():
        return False
    return len(data) < EMBEDDED_IMAGE_MAX_SIZE


def attachments(msg: EmailMessage, skip_embedded_images: bool) -> tuple[list[tuple[str, bytes]], list[str]]:
    """(pièces jointes à enregistrer [(nom d'origine, contenu)], noms des images intégrées ignorées)."""
    html = html_source(msg) if skip_embedded_images else ""
    kept, skipped = [], []
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not filename:
            continue
        data = part.get_payload(decode=True) or b""
        if skip_embedded_images and is_embedded_image(part, data, html):
            skipped.append(filename)
        else:
            kept.append((filename, data))
    return kept, skipped
