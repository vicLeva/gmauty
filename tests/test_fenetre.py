"""La fenêtre s'ouvre et se remplit avec les réglages (sans Gmail). Lancer : python -m unittest -v"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gmauty import fenetre, reglages  # noqa: E402
from gmauty.nommage import NAME_PARTS  # noqa: E402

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
        patch = mock.patch.object(reglages, "keyring", None)  # ne lit pas le vrai gestionnaire Windows
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, config_text=None):
        d = Path(tempfile.mkdtemp())
        if config_text is not None:
            (d / "config.json").write_text(config_text, encoding="utf-8")
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        window = fenetre.App(root, d / "config.json")
        root.update()
        return window

    def test_premier_lancement_ouvre_les_reglages(self):
        w = self.open()
        self.assertEqual(w.tabs.index("current"), 1)
        self.assertEqual(w.label.get(), reglages.DEFAULT_LABEL)
        self.assertIn("Remplir les réglages", w.status.cget("text"))
        self.assertEqual(w.chosen_order(), ["date", "expediteur", "objet", "original"])
        self.assertTrue(w.skip_images.get())

    def test_reglages_existants_affiches(self):
        w = self.open('{"adresse_gmail": "maman@gmail.com", "libelle_gmail": "Factures", '
                      '"dossier_destination": "C:/Archives", "ordre_nom": ["objet", "date"], '
                      '"ignorer_images_integrees": false}')
        self.assertEqual((w.address.get(), w.label.get(), w.dest.get()), ("maman@gmail.com", "Factures", "C:/Archives"))
        self.assertEqual([v.get() for v in w.order], ["Objet", "Date", fenetre.NO_PART, fenetre.NO_PART])
        self.assertFalse(w.skip_images.get())
        self.assertEqual(w.example.cget("text"), "Exemple : Facture-n4521_2026-12-15.pdf")

    def test_apercu_suit_le_choix(self):
        w = self.open()
        w.order[0].set(fenetre.NO_PART)
        w.order[3].set(NAME_PARTS["date"])
        w.root.update()
        self.assertEqual(w.chosen_order(), ["expediteur", "objet", "date"])
        self.assertEqual(w.example.cget("text"), "Exemple : Plomberie-Martin_Facture-n4521_2026-12-15.pdf")

    def test_reglages_du_tri_affiches(self):
        w = self.open('{"adresse_gmail": "maman@gmail.com", "libelle_gmail": "Factures", '
                      '"dossier_destination": "C:/Archives", "dossier_majeurs": "D:/Majeurs", '
                      '"tri_parties": ["objet"]}')
        self.assertEqual(w.persons_dir.get(), "D:/Majeurs")
        self.assertEqual({p: v.get() for p, v in w.sort_parts.items()},
                         {"expediteur": False, "objet": True, "original": False})

    def test_toute_la_boite_grise_le_libelle(self):
        w = self.open('{"adresse_gmail": "maman@gmail.com", "libelle_gmail": "0-Auto", '
                      '"dossier_destination": "C:/Archives", "toute_la_boite": true}')
        self.assertTrue(w.whole_inbox.get())
        self.assertEqual(str(w.label_box.cget("state")), "disabled")
        w.whole_inbox.set(False)
        w.refresh_label_box()
        self.assertEqual(str(w.label_box.cget("state")), "normal")

    def test_conseil_mode_essai_pour_toute_la_boite(self):
        w = self.open()
        w.whole_inbox.set(True)
        w.on_whole_inbox()
        self.assertIn("Mode essai", w.status.cget("text"))

    def test_liste_des_libelles_remplie(self):
        w = self.open()
        w.events.put(("labels", ["0-Auto", "Factures"]))
        w.poll()
        self.assertEqual(list(w.label_box.cget("values")), ["0-Auto", "Factures"])

    def test_tri_sans_expediteur_par_defaut(self):
        w = self.open()
        self.assertEqual({p: v.get() for p, v in w.sort_parts.items()},
                         {"expediteur": False, "objet": True, "original": True})

    def test_mode_essai(self):
        w = self.open()
        self.assertFalse(w.essai.get())  # désactivé à chaque lancement
        self.assertFalse(w.essai_banner.winfo_ismapped())
        w.essai.set(True)
        w.refresh_essai()
        w.tabs.select(0)
        w.root.update()
        self.assertTrue(w.essai_banner.winfo_manager())

    def test_trier_sans_dossier_des_majeurs_renvoie_aux_reglages(self):
        w = self.open('{"adresse_gmail": "maman@gmail.com", "libelle_gmail": "Factures", '
                      '"dossier_destination": "C:/Archives"}')
        w.tabs.select(0)
        w.start_sort()
        self.assertEqual(w.tabs.index("current"), 1)
        self.assertIn("dossier des majeurs", w.status.cget("text"))

    def test_telecharger_sans_reglages_renvoie_aux_reglages(self):
        w = self.open()
        w.tabs.select(0)
        w.start_download()
        self.assertEqual(w.tabs.index("current"), 1)


if __name__ == "__main__":
    unittest.main()
