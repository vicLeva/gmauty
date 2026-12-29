"""Tri des fichiers du dossier d'arrivée dans le dossier de chaque majeur. Lancer : python -m unittest -v"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gmauty import reglages, tri  # noqa: E402
from gmauty.nommage import DEFAULT_ORDER, SEARCHABLE_PARTS  # noqa: E402

ALL = list(SEARCHABLE_PARTS)


def found(filename, persons, parts=ALL, order=DEFAULT_ORDER):
    return tri.matching_persons(filename, {p: Path(p) for p in persons}, order, parts)


class Majeurs(unittest.TestCase):
    def test_dossiers_en_majuscules(self):
        master = Path(tempfile.mkdtemp())
        for name in ["DUPONT", "MARTIN-DUPONT", "BÉNARD", "D'ARC", "Archives", "DUPONT JEAN",
                     "2024", "ARRIVEE"]:
            (master / name).mkdir()
        (master / "LISEZMOI").write_text("un fichier, pas un dossier")
        self.assertEqual(sorted(tri.person_folders(master, master / "ARRIVEE")),
                         ["BÉNARD", "D'ARC", "DUPONT", "MARTIN-DUPONT"])


class Correspondance(unittest.TestCase):
    def test_nom_exact_sans_tenir_compte_des_majuscules(self):
        self.assertEqual(found("2026-12-15_Caf_Courrier-dupont_scan.pdf", ["DUPONT"]), ["DUPONT"])
        self.assertEqual(found("2026-12-15_Caf_Courrier-Dupontel_scan.pdf", ["DUPONT"]), [])
        self.assertEqual(found("2026-12-15_Caf_Martinez_scan.pdf", ["MARTIN"]), [])

    def test_accents(self):
        self.assertEqual(found("2026-12-15_Caf_Benard_scan.pdf", ["BÉNARD"]), ["BÉNARD"])

    def test_nom_compose(self):
        for name in ["Courrier-Martin-Dupont", "Courrier-MARTINDUPONT", "martindupont"]:
            self.assertEqual(found(f"2026-12-15_Caf_{name}_scan.pdf", ["MARTIN-DUPONT"]), ["MARTIN-DUPONT"], name)
        self.assertEqual(found("2026-12-15_Caf_Courrier-Martin_scan.pdf", ["MARTIN-DUPONT"]), [])

    def test_plusieurs_majeurs(self):
        self.assertEqual(found("2026-12-15_Caf_Dupont-et-Benard_scan.pdf", ["DUPONT", "BÉNARD"]), ["DUPONT", "BÉNARD"])

    def test_parties_choisies(self):
        name = "2026-12-15_Jean-Dupont_Releve-Martin_scan.pdf"  # expéditeur Dupont, objet Martin
        self.assertEqual(found(name, ["DUPONT", "MARTIN"]), ["DUPONT", "MARTIN"])
        self.assertEqual(found(name, ["DUPONT", "MARTIN"], parts=["objet", "original"]), ["MARTIN"])

    def test_ajout_a_la_main_toujours_pris_en_compte(self):
        name = "2026-12-15_Banque_Releve_scan-12_DUPONT.pdf"
        self.assertEqual(found(name, ["DUPONT"], parts=[]), ["DUPONT"])
        self.assertEqual(found("2026-12-15_Banque_Releve_scan-12_2_Dupont.pdf", ["DUPONT"], parts=[]), ["DUPONT"])

    def test_autre_ordre(self):
        order = ["objet", "date", "expediteur"]
        self.assertEqual(found("Releve_2026-12-15_Dupont.pdf", ["DUPONT"], parts=["objet"], order=order), [])
        self.assertEqual(found("Releve_2026-12-15_Dupont_DUPONT.pdf", ["DUPONT"], parts=["objet"], order=order),
                         ["DUPONT"])

    def test_fichier_pose_a_la_main(self):
        # pas un nom de Gmauty : tout le nom est lu, même avec aucune partie cochée
        self.assertEqual(found("scan DUPONT.pdf", ["DUPONT"], parts=[]), ["DUPONT"])
        self.assertEqual(found("Facture_eau_dupont_mars.pdf", ["DUPONT"], parts=[]), ["DUPONT"])

    def test_nom_sur_deux_parties_ignore(self):
        self.assertEqual(found("2026-12-15_Jean-Martin_Dupont_scan.pdf", ["MARTIN-DUPONT"]), [])


class Tri(unittest.TestCase):
    def setUp(self):
        self.master = Path(tempfile.mkdtemp()) / "Majeurs"
        self.arrival = self.master / "Arrivée"  # le dossier d'arrivée peut être dans le dossier des majeurs
        self.arrival.mkdir(parents=True)
        for name in ["DUPONT", "BÉNARD"]:
            (self.master / name).mkdir()
        self.program = Path(tempfile.mkdtemp())
        self.config = reglages.with_defaults({"dossier_destination": str(self.arrival),
                                              "dossier_majeurs": str(self.master)})

    def add(self, *names):
        for name in names:
            (self.arrival / name).write_text(name, encoding="utf-8")

    def run_sort(self, essai=False):
        lines = []
        tri.sort_files(self.config, self.program, essai, lines.append)
        return "\n".join(lines)

    def names(self, folder):
        return sorted(p.name for p in folder.iterdir() if p.is_file())

    def test_tri(self):
        self.add("2026-12-15_Caf_Courrier-Dupont_scan.pdf", "2026-12-15_Impots_Avis_scan_Benard.pdf",
                 "2026-12-15_Banque_Releve_scan.pdf", "2026-12-15_Caf_Dupont-Benard_scan.pdf",
                 "gmauty_mails_traites.txt", "gmauty_journal_telechargements.csv", "Gmauty.exe",
                 "mails_deja_traites.txt", "journal_pieces_jointes.csv", "desktop.ini", "~$lettre.docx")
        out = self.run_sort()
        self.assertEqual(self.names(self.master / "DUPONT"), ["2026-12-15_Caf_Courrier-Dupont_scan.pdf"])
        self.assertEqual(self.names(self.master / "BÉNARD"), ["2026-12-15_Impots_Avis_scan_Benard.pdf"])
        self.assertEqual(self.names(self.arrival), [
            "2026-12-15_Banque_Releve_scan.pdf", "2026-12-15_Caf_Dupont-Benard_scan.pdf", "Gmauty.exe",
            "desktop.ini", "gmauty_journal_telechargements.csv", "gmauty_journal_tri.csv", "gmauty_mails_traites.txt",
            "journal_pieces_jointes.csv", "mails_deja_traites.txt", "~$lettre.docx"])
        self.assertIn("2026-12-15_Banque_Releve_scan.pdf : aucun majeur trouvé", out)
        self.assertIn("plusieurs : BÉNARD, DUPONT", out)
        self.assertIn("2 fichier(s) rangés, 2 à trier à la main", out)
        journal = (self.arrival / tri.SORT_JOURNAL_NAME).read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(journal), 3)  # en-tête + 2 fichiers

    def test_essai(self):
        self.add("2026-12-15_Caf_Courrier-Dupont_scan.pdf")
        out = self.run_sort(essai=True)
        self.assertIn("->  DUPONT", out)
        self.assertIn("Rien n'a été déplacé", out)
        self.assertEqual(self.names(self.master / "DUPONT"), [])
        self.assertFalse((self.arrival / tri.SORT_JOURNAL_NAME).exists())

    def test_meme_nom_deja_dans_le_dossier(self):
        (self.master / "DUPONT" / "scan_DUPONT.pdf").write_text("ancien")
        self.add("scan_DUPONT.pdf")
        self.assertIn("(sous le nom scan_DUPONT_2.pdf)", self.run_sort())
        self.assertEqual((self.master / "DUPONT" / "scan_DUPONT.pdf").read_text(), "ancien")

    def test_dossier_des_majeurs_introuvable(self):
        self.config["dossier_majeurs"] = str(self.master / "inexistant")
        with self.assertRaisesRegex(reglages.ConfigError, "introuvable"):
            self.run_sort()

    def test_aucun_majeur(self):
        self.config["dossier_majeurs"] = str(self.arrival)
        with self.assertRaisesRegex(reglages.ConfigError, "MAJUSCULES"):
            self.run_sort()


if __name__ == "__main__":
    unittest.main()
