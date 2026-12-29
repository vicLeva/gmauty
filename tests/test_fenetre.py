"""La fenêtre s'ouvre et se remplit avec les réglages (sans Gmail). Lancer : python -m unittest -v"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402
import gmauty  # noqa: E402

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAS_DISPLAY = True
except Exception:  # pas d'écran (serveur)
    HAS_DISPLAY = False


@unittest.skipUnless(HAS_DISPLAY, "pas d'affichage disponible")
class Fenetre(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(gmauty, "keyring", None)  # ne lit pas le vrai gestionnaire Windows
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, config_text=None):
        d = Path(tempfile.mkdtemp())
        if config_text is not None:
            (d / "config.json").write_text(config_text, encoding="utf-8")
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        window = app.App(root, d / "config.json")
        root.update()
        return window

    def test_premier_lancement_ouvre_les_reglages(self):
        w = self.open()
        self.assertEqual(w.tabs.index("current"), 1)
        self.assertEqual(w.label.get(), gmauty.DEFAULT_LABEL)
        self.assertIn("Remplir les réglages", w.status.cget("text"))

    def test_reglages_existants_affiches(self):
        w = self.open('{"adresse_gmail": "maman@gmail.com", "libelle_gmail": "Factures", '
                      '"dossier_destination": "C:/Archives"}')
        self.assertEqual((w.address.get(), w.label.get(), w.dest.get()), ("maman@gmail.com", "Factures", "C:/Archives"))

    def test_telecharger_sans_reglages_renvoie_aux_reglages(self):
        w = self.open()
        w.tabs.select(0)
        w.start_download(essai=False)
        self.assertEqual(w.tabs.index("current"), 1)


if __name__ == "__main__":
    unittest.main()
