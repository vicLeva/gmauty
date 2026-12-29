"""Fichier gmauty.log à côté du programme, pour aider à distance en cas de problème.

On y note la version, les actions, les avertissements et les erreurs (avec le détail
technique) ; pas l'objet ni l'expéditeur des mails.
"""

from __future__ import annotations

import logging
import platform
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import VERSION

LOG_NAME = "gmauty.log"
logger = logging.getLogger("gmauty")


def start(folder: Path) -> None:
    try:
        # 500 Ko au plus, plus l'ancien fichier (gmauty.log.1)
        handler = RotatingFileHandler(folder / LOG_NAME, maxBytes=500_000, backupCount=1, encoding="utf-8")
    except OSError:  # dossier en lecture seule : pas de fichier, le programme marche quand même
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.info("Gmauty %s démarre (Windows %s, Python %s)", VERSION, platform.version(), platform.python_version())
