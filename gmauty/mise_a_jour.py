"""Une nouvelle version de Gmauty est-elle publiée sur GitHub ?"""

from __future__ import annotations

import json
import re
import urllib.request

from . import VERSION

RELEASES_API = "https://api.github.com/repos/vicLeva/gmauty/releases/latest"
RELEASES_PAGE = "https://github.com/vicLeva/gmauty/releases/latest"


def version_numbers(tag: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", tag))


def latest_version(installed: str = VERSION) -> str | None:
    """Numéro de la version publiée si elle est plus récente, sinon None (ou hors ligne)."""
    if installed == "dev":  # lancé depuis les sources
        return None
    try:
        request = urllib.request.Request(RELEASES_API, headers={"User-Agent": "gmauty"})
        with urllib.request.urlopen(request, timeout=3) as response:
            latest = json.load(response)["tag_name"]
    except Exception:
        return None
    return latest if version_numbers(latest) > version_numbers(installed) else None
