"""Tout ce qui parle à Gmail, par IMAP.

Gmauty ne gère que Gmail pour l'instant. Pour un autre fournisseur (Outlook, Orange…),
ajouter un module voisin offrant les mêmes fonctions : les autres fichiers n'en
dépendent qu'à travers elles. Les recherches et identifiants ci-dessous sont propres à Gmail.
"""

from __future__ import annotations

import base64
import imaplib
import re

SERVER = "imap.gmail.com"
APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"


class LoginRefused(Exception):
    """Gmail refuse la connexion ; le message est la réponse de Gmail (sans le mot de passe)."""


def try_login(address: str, password: str) -> imaplib.IMAP4_SSL:
    """Nouvelle connexion à chaque essai : Gmail peut couper après un mot de passe refusé."""
    try:
        # délai : sans lui, une connexion Wi-Fi coupée en plein travail bloquerait la fenêtre
        imap = imaplib.IMAP4_SSL(SERVER, timeout=60)
    except OSError as exc:
        raise ConnectionError(f"Impossible de joindre Gmail : Internet est-il coupé ? ({exc})") from exc
    try:
        imap.login(address, password)
        return imap
    except imaplib.IMAP4.error as exc:
        try:
            imap.shutdown()
        except Exception:
            pass
        reason = exc.args[0] if exc.args else exc
        if isinstance(reason, bytes):
            reason = reason.decode(errors="replace")
        raise LoginRefused(str(reason)) from exc


def logout(imap: imaplib.IMAP4_SSL) -> None:
    try:
        imap.logout()
    except Exception:
        pass


# ---------------------------------------------------------------- libellés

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


def open_label(imap: imaplib.IMAP4_SSL, label: str) -> bool:
    """Ouvre le libellé en lecture seule (Gmail n'est jamais modifié) ; False s'il n'existe pas."""
    typ, _ = imap.select(quote_mailbox(label), readonly=True)
    return typ == "OK"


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


# ---------------------------------------------------------------- mails

def search_with_attachments(imap: imaplib.IMAP4_SSL) -> list[bytes]:
    """Mails du libellé ouvert qui ont une pièce jointe (recherche Gmail)."""
    typ, data = imap.uid("SEARCH", "X-GM-RAW", '"has:attachment"')
    if typ != "OK":
        raise RuntimeError(f"Recherche impossible : {data}")
    return data[0].split() if data and data[0] else []


def mail_ids(imap: imaplib.IMAP4_SSL, uids: list[bytes]) -> dict[bytes, str]:
    """Identifiant Gmail de chaque mail : il ne change pas, même si on change les libellés.
    Demandés par lots : le libellé grossit avec le temps (les mails y restent)."""
    ids: dict[bytes, str] = {}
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
    for uid in uids:  # absent de la réponse : identifiant de secours, stable dans le libellé
        ids.setdefault(uid, "uid:" + uid.decode())
    return ids


def fetch_message(imap: imaplib.IMAP4_SSL, uid: bytes) -> bytes | None:
    """Contenu complet du mail ; PEEK : le mail n'est pas marqué comme lu."""
    typ, data = imap.uid("FETCH", uid, "(BODY.PEEK[])")
    if typ != "OK" or not data or not isinstance(data[0], tuple):
        return None
    return data[0][1]
