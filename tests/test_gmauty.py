"""Tests hors connexion : nommage, lecture des mails, réglages. Lancer : python -m unittest -v"""

import email
import email.policy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gmauty as cpj  # noqa: E402

CONFIG = dict(cpj.ADVANCED_DEFAULTS)


def make_mail(subject, sender, body, files, html=False, inline_logo=False):
    m = EmailMessage()
    m["Subject"] = subject
    m["From"] = sender
    m["Date"] = "Tue, 15 Dec 2026 10:30:00 +0100"
    if html:
        m.set_content("<html><body><p>Bonjour,<br>ci-joint la <b>facture n°4521</b>.</p>"
                      "<style>p{}</style></body></html>", subtype="html")
    else:
        m.set_content(body)
    if inline_logo:
        m.add_attachment(b"\x89PNG", maintype="image", subtype="png", filename="logo.png", disposition="inline")
    for name, data, maintype, subtype in files:
        m.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    # aller-retour en octets, comme ce que renvoie le serveur IMAP
    return email.message_from_bytes(m.as_bytes(), policy=email.policy.default)


class Nommage(unittest.TestCase):
    def test_nom_complet(self):
        msg = make_mail("TR: RE: Devis rénovation cuisine", '"Société Dupré & Fils" <contact@dupre.fr>',
                        "Voici le devis.", [("Devis n°12 (v2).PDF", b"%PDF", "application", "pdf")])
        self.assertEqual(cpj.build_name(CONFIG, msg, "Devis n°12 (v2).PDF", ""),
                         "2026-12-15_Societe-Dupre-Fils_Devis-renovation-cuisine_Devis-n12-v2.pdf")

    def test_sans_objet(self):
        msg = make_mail("", "x@y.z", "texte", [])
        self.assertEqual(cpj.build_name(CONFIG, msg, "été 2026 – relevé.xlsx", ""),
                         "2026-12-15_x_ete-2026-releve.xlsx")

    def test_regle(self):
        config = dict(CONFIG, modele_nom="{date}_{ref}_{original}",
                      regles=[{"champ": "ref", "motif": r"facture\s*n[°o]?\s*(\d+)"}])
        msg = make_mail("Facture", "a@b.c", "", [], html=True)
        body = cpj.body_text(msg)
        self.assertEqual(cpj.build_name(config, msg, "scan.pdf", body), "2026-12-15_4521_scan.pdf")

    def test_nom_unique(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.pdf").write_bytes(b"")
            (Path(d) / "a_2.pdf").write_bytes(b"")
            self.assertEqual(cpj.unique_path(Path(d), "a.pdf").name, "a_3.pdf")


class LectureMail(unittest.TestCase):
    def test_logo_integre_ignore(self):
        msg = make_mail("Objet", "a@b.c", "texte", [("doc.pdf", b"%PDF", "application", "pdf")], inline_logo=True)
        self.assertEqual([n for n, _ in cpj.attachments(msg, True)], ["doc.pdf"])
        self.assertEqual(len(cpj.attachments(msg, False)), 2)

    def test_corps_html(self):
        msg = make_mail("Objet", "a@b.c", "", [], html=True)
        self.assertEqual(cpj.body_text(msg), "Bonjour, ci-joint la facture n°4521 .")


class Libelles(unittest.TestCase):
    def test_utf7_aller_retour(self):
        for name in ["0-Auto", "Reçus & factures", "Clients/Été"]:
            self.assertEqual(cpj.imap_utf7_decode(cpj.imap_utf7(name)), name)
        self.assertEqual(cpj.quote_mailbox("Été"), '"&AMk-t&AOk-"')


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
            self.assertEqual(cpj.load_config(self.config_with_dest(raw))["dossier_destination"], expected, raw)

    def test_reglage_manquant(self):
        with self.assertRaises(cpj.ConfigError):
            cpj.load_config(self.write('{"adresse_gmail": "a@gmail.com"}'))

    def test_fichier_mal_ecrit(self):
        with self.assertRaises(cpj.ConfigError):
            cpj.load_config(self.write('{"adresse_gmail": "a@gmail.com" "libelle_gmail": "x"}'))

    def test_enregistrement(self):
        path = self.write("{}")
        config = dict(CONFIG, adresse_gmail="a@gmail.com", libelle_gmail="0-Auto", dossier_destination="C:/x")
        cpj.save_config(path, config)
        self.assertEqual(cpj.read_config_file(path),
                         {"adresse_gmail": "a@gmail.com", "libelle_gmail": "0-Auto", "dossier_destination": "C:/x"})

    def test_guillemets_copier_chemin(self):
        self.assertEqual(cpj.normalize_path('"C:\\Users\\moi\\Pieces"'), "C:\\Users\\moi\\Pieces")


class MiseAJour(unittest.TestCase):
    def check(self, installed, latest=None, error=False):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(json.dumps({"tag_name": latest}).encode())
        opener = mock.Mock(side_effect=OSError("hors ligne") if error else None, return_value=response)
        out = io.StringIO()
        with mock.patch.object(cpj, "VERSION", installed), \
                mock.patch.object(cpj.urllib.request, "urlopen", opener), redirect_stdout(out):
            cpj.check_update()
        return out.getvalue(), opener

    def test_nouvelle_version(self):
        out, _ = self.check("v1.3.0", "v1.10.0")  # 10 > 3 : comparaison en nombres, pas en texte
        self.assertIn("Nouvelle version disponible (v1.10.0)", out)

    def test_a_jour(self):
        self.assertEqual(self.check("v1.3.0", "v1.3.0")[0], "")
        self.assertEqual(self.check("v1.3.0", "v1.2.0")[0], "")

    def test_hors_ligne(self):
        self.assertEqual(self.check("v1.3.0", error=True)[0], "")

    def test_depuis_les_sources(self):
        out, opener = self.check("dev", "v9.0.0")
        self.assertEqual(out, "")
        opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
