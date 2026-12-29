"""Tests hors connexion : nommage, lecture des mails, réglages. Lancer : python -m unittest -v"""

import email
import email.policy
import io
import json
import sys
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gmauty import gmail, mails, mise_a_jour, nommage, reglages  # noqa: E402

ORDER = nommage.DEFAULT_ORDER
LOGO_HTML = '<html><body><p>Bonjour</p><img src="cid:logo123"></body></html>'


def make_mail(subject, sender, body, files, html=None, inline_image=None):
    """inline_image : (nom, contenu, Content-ID) d'une image placée dans le mail."""
    m = EmailMessage()
    m["Subject"] = subject
    m["From"] = sender
    m["Date"] = "Tue, 15 Dec 2026 10:30:00 +0100"
    m.set_content(body)
    if html:
        m.add_alternative(html, subtype="html")
    if inline_image:
        name, data, cid = inline_image
        m.add_attachment(data, maintype="image", subtype="png", filename=name,
                         disposition="inline", cid=f"<{cid}>")
    for name, data, maintype, subtype in files:
        m.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    # aller-retour en octets, comme ce que renvoie le serveur IMAP
    return email.message_from_bytes(m.as_bytes(), policy=email.policy.default)


def kept_names(msg, skip=True):
    return [n for n, _ in mails.attachments(msg, skip)[0]]


class Nommage(unittest.TestCase):
    def test_nom_complet(self):
        msg = make_mail("TR: RE: Devis rénovation cuisine", '"Société Dupré & Fils" <contact@dupre.fr>',
                        "Voici le devis.", [("Devis n°12 (v2).PDF", b"%PDF", "application", "pdf")])
        self.assertEqual(nommage.build_name(ORDER, msg, "Devis n°12 (v2).PDF"),
                         "2026-12-15_Societe-Dupre-Fils_Devis-renovation-cuisine_Devis-n12-v2.pdf")

    def test_sans_objet(self):
        msg = make_mail("", "x@y.z", "texte", [])
        self.assertEqual(nommage.build_name(ORDER, msg, "été 2026 – relevé.xlsx"),
                         "2026-12-15_x_sans-objet_ete-2026-releve.xlsx")  # chaque partie garde sa place

    def test_ordre_choisi(self):
        msg = make_mail("Facture", "Martin <a@b.c>", "", [])
        self.assertEqual(nommage.build_name(["expediteur", "date"], msg, "scan.pdf"), "Martin_2026-12-15.pdf")
        self.assertEqual(nommage.example_name(["objet", "original"]), "Facture-n4521_scan-0012.pdf")

    def test_ordre_lu_dans_config(self):
        self.assertEqual(nommage.clean_order(["objet", "inconnu", "objet", "date"]), ["objet", "date"])
        self.assertEqual(nommage.clean_order([]), ORDER)
        self.assertEqual(nommage.clean_order("date"), ORDER)

    def test_parties_vides_remplacees(self):
        self.assertEqual(nommage.join_parts(["date", "objet", "original"], {"original": "-"}, "PDF"),
                         "sans-date_sans-objet_sans-nom.pdf")

    def test_longueur_max_par_partie(self):
        long = "-".join(["mot"] * 100)
        name = nommage.join_parts(["objet", "original"], {"objet": long, "original": "scan"}, "pdf")
        objet, original = name[:-len(".pdf")].split("_")
        self.assertLessEqual(len(objet), nommage.MAX_PART_LENGTH)
        self.assertFalse(objet.endswith("-"))
        self.assertEqual(original, "scan")  # la dernière partie n'est pas coupée

    def test_nom_unique(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.pdf").write_bytes(b"")
            (Path(d) / "a_2.pdf").write_bytes(b"")
            self.assertEqual(nommage.unique_path(Path(d), "a.pdf").name, "a_3.pdf")


class ImagesIntegrees(unittest.TestCase):
    def test_logo_ignore(self):
        msg = make_mail("Objet", "a@b.c", "texte", [("doc.pdf", b"%PDF", "application", "pdf")],
                        html=LOGO_HTML, inline_image=("logo.png", b"\x89PNG" * 10, "logo123"))
        self.assertEqual(kept_names(msg), ["doc.pdf"])
        self.assertEqual(mails.attachments(msg, True)[1], ["logo.png"])
        self.assertEqual(kept_names(msg, skip=False), ["logo.png", "doc.pdf"])

    def test_image_non_affichee_gardee(self):
        # « inline » mais le texte du mail ne l'affiche pas : c'est une vraie pièce jointe
        msg = make_mail("Objet", "a@b.c", "texte", [], html="<p>Bonjour</p>",
                        inline_image=("photo.png", b"\x89PNG", "photo1"))
        self.assertEqual(kept_names(msg), ["photo.png"])

    def test_grande_image_gardee(self):
        big = b"\x89PNG" + b"0" * mails.EMBEDDED_IMAGE_MAX_SIZE
        msg = make_mail("Objet", "a@b.c", "texte", [], html=LOGO_HTML,
                        inline_image=("scan.png", big, "logo123"))
        self.assertEqual(kept_names(msg), ["scan.png"])

    def test_pdf_affiche_garde(self):
        # seules les images peuvent être ignorées
        m = EmailMessage()
        m["Subject"], m["From"] = "x", "a@b.c"
        m.set_content("texte")
        m.add_alternative('<a href="cid:doc1">doc</a>', subtype="html")
        m.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="doc.pdf", cid="<doc1>")
        msg = email.message_from_bytes(m.as_bytes(), policy=email.policy.default)
        self.assertEqual(kept_names(msg), ["doc.pdf"])


class LectureMail(unittest.TestCase):
    def test_corps_html(self):
        m = EmailMessage()
        m.set_content("<html><body><p>Bonjour,<br>ci-joint la <b>facture n°4521</b>.</p>"
                      "<style>p{}</style></body></html>", subtype="html")
        msg = email.message_from_bytes(m.as_bytes(), policy=email.policy.default)
        self.assertEqual(mails.body_text(msg), "Bonjour, ci-joint la facture n°4521 .")


class Libelles(unittest.TestCase):
    def test_utf7_aller_retour(self):
        for name in ["0-Auto", "Reçus & factures", "Clients/Été"]:
            self.assertEqual(gmail.imap_utf7_decode(gmail.imap_utf7(name)), name)
        self.assertEqual(gmail.quote_mailbox("Été"), '"&AMk-t&AOk-"')


class Reglages(unittest.TestCase):
    def write(self, text):
        d = Path(tempfile.mkdtemp())
        path = d / "config.json"
        path.write_text(text, encoding="utf-8")
        return path

    def config_with_dest(self, dest):
        return self.write('{"adresse_gmail": "a@gmail.com", "libelle_gmail": "0-Auto", '
                          '"dossier_destination": "' + dest + '"}')

    def test_chemins_windows(self):
        cases = {
            r"C:\temp\new": r"C:\temp\new",  # \t et \n ne doivent pas devenir tabulation / retour
            r"C:\\temp\\new": r"C:\temp\new",
            "C:/temp/new": "C:/temp/new",
            r"\\serveur\partage": r"\\serveur\partage",
        }
        for raw, expected in cases.items():
            self.assertEqual(reglages.load_config(self.config_with_dest(raw))["dossier_destination"], expected, raw)

    def test_reglage_manquant(self):
        with self.assertRaises(reglages.ConfigError):
            reglages.load_config(self.write('{"adresse_gmail": "a@gmail.com"}'))

    def test_fichier_mal_ecrit(self):
        with self.assertRaises(reglages.ConfigError):
            reglages.load_config(self.write('{"adresse_gmail": "a@gmail.com" "libelle_gmail": "x"}'))

    def test_reglages_avances_par_defaut(self):
        config = reglages.load_config(self.config_with_dest("C:/x"))
        self.assertEqual(config["ordre_nom"], ORDER)
        self.assertTrue(config["ignorer_images_integrees"])

    def test_enregistrement(self):
        path = self.write("{}")
        config = reglages.with_defaults({"adresse_gmail": "a@gmail.com", "libelle_gmail": "0-Auto",
                                         "dossier_destination": "C:/x", "ordre_nom": ["objet", "date"],
                                         "ignorer_images_integrees": False, "dossier_majeurs": '"D:\\Majeurs"',
                                         "tri_parties": ["original", "objet", "date"]})
        reglages.save_config(path, config)
        self.assertEqual(reglages.read_config_file(path),
                         {"adresse_gmail": "a@gmail.com", "libelle_gmail": "0-Auto", "dossier_destination": "C:/x",
                          "dossier_majeurs": "D:\\Majeurs", "ordre_nom": ["objet", "date"],
                          "ignorer_images_integrees": False, "tri_parties": ["objet", "original"]})
        self.assertEqual(reglages.load_config(path)["ordre_nom"], ["objet", "date"])

    def test_ancien_fichier_de_reglages_renomme(self):
        d = Path(tempfile.mkdtemp())
        (d / "config.json").write_text("{}", encoding="utf-8")
        with mock.patch.object(reglages, "app_dir", return_value=d):
            self.assertEqual(reglages.config_path(), d / "gmauty_config.json")
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["gmauty_config.json"])

    def test_guillemets_copier_chemin(self):
        self.assertEqual(reglages.normalize_path('"C:\\Users\\moi\\Pieces"'), "C:\\Users\\moi\\Pieces")


class MiseAJour(unittest.TestCase):
    def latest(self, installed, published=None, error=False):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(json.dumps({"tag_name": published}).encode())
        opener = mock.Mock(side_effect=OSError("hors ligne") if error else None, return_value=response)
        with mock.patch.object(mise_a_jour.urllib.request, "urlopen", opener):
            return mise_a_jour.latest_version(installed), opener

    def test_nouvelle_version(self):
        self.assertEqual(self.latest("v1.3.0", "v1.10.0")[0], "v1.10.0")  # 10 > 3 : en nombres, pas en texte

    def test_a_jour(self):
        self.assertIsNone(self.latest("v1.3.0", "v1.3.0")[0])
        self.assertIsNone(self.latest("v1.3.0", "v1.2.0")[0])

    def test_hors_ligne(self):
        self.assertIsNone(self.latest("v1.3.0", error=True)[0])

    def test_depuis_les_sources(self):
        result, opener = self.latest("dev", "v9.0.0")
        self.assertIsNone(result)
        opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
