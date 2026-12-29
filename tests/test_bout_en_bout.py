"""Parcours complet contre un faux serveur Gmail : réglages, téléchargement, relance.

Le faux serveur renvoie les réponses dans le format observé avec le vrai Gmail.
Lancer : python -m unittest -v
"""

import imaplib
import sys
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gmauty import gmail, reglages, telechargement, traces  # noqa: E402

GOOD_PASSWORD = "abcdabcdabcdabcd"


def raw_mail(subject, files, inline_logo=False):
    m = EmailMessage()
    m["Subject"] = subject
    m["From"] = '"Plomberie Martin" <contact@martin.fr>'
    m["Date"] = "Tue, 15 Dec 2026 10:30:00 +0100"
    m["Message-ID"] = f"<{abs(hash(subject))}@martin.fr>"
    m.set_content("Bonjour, ci-joint le document.")
    if inline_logo:  # logo de signature affiché dans le texte du mail
        m.add_alternative('<p>Bonjour</p><img src="cid:logo1">', subtype="html")
        m.add_attachment(b"\x89PNG", maintype="image", subtype="png", filename="logo.png",
                         disposition="inline", cid="<logo1>")
    for name, data in files:
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return m.as_bytes()


class FakeGmail:
    """Faux imaplib.IMAP4_SSL : un libellé « 0-Auto » avec trois mails."""

    instances = []
    mailboxes = {
        "0-Auto": {
            1: (1001, raw_mail("Facture n°4521", [("scan_0012.pdf", b"%PDF-1")])),
            2: (1002, raw_mail("Logo seul", [], inline_logo=True)),
            3: (1003, raw_mail("TR: Devis cuisine", [("devis.pdf", b"%PDF-2"), ("plan.jpg", b"JPG")])),
        },
        "INBOX": {
            7: (1001, raw_mail("Facture n°4521", [("scan_0012.pdf", b"%PDF-1")])),  # aussi dans 0-Auto
            8: (2001, raw_mail("Avis d'imposition", [("avis.pdf", b"%PDF-3")])),
        },
    }

    def __init__(self, host, timeout=None):
        self.selected = None
        self.commands = []
        FakeGmail.instances.append(self)

    def login(self, user, password):
        if password != GOOD_PASSWORD:
            raise imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        return "OK", [b"authenticated"]

    def select(self, mailbox, readonly=False):
        self.commands.append(("SELECT" if not readonly else "EXAMINE", mailbox))
        name = gmail.imap_utf7_decode(mailbox.strip('"'))
        if name not in self.mailboxes:
            return "NO", [b"[NONEXISTENT] Unknown Mailbox"]
        self.selected = self.mailboxes[name]
        return "OK", [str(len(self.selected)).encode()]

    def list(self):
        return "OK", [
            b'(\\HasNoChildren) "/" "0-Auto"',
            b'(\\HasNoChildren) "/" "INBOX"',
            b'(\\HasNoChildren) "/" "Re&AOc-us"',
            b'(\\HasChildren \\Noselect) "/" "[Gmail]"',
            b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"',
        ]

    def uid(self, command, *args):
        self.commands.append((command,) + args)
        if command == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in self.selected)]
        if command == "FETCH":
            uids = [int(u) for u in (args[0].decode() if isinstance(args[0], bytes) else args[0]).split(",")]
            what = args[1]
            if what == "(X-GM-MSGID)":
                return "OK", [f"{n} (X-GM-MSGID {self.selected[u][0]} UID {u})".encode()
                              for n, u in enumerate(uids, 1)]
            if what == "(BODY.PEEK[])":
                u = uids[0]
                body = self.selected[u][1]
                return "OK", [(f"1 (UID {u} BODY[] {{{len(body)}}}".encode(), body), b")"]
        return "NO", [b"unsupported in fake"]

    def logout(self):
        return "BYE", [b""]

    def shutdown(self):
        pass


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, password):
        self.store[(service, user)] = password

    def delete_password(self, service, user):
        self.store.pop((service, user), None)


class BoutEnBout(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.config_path = self.dir / "config.json"
        self.out = self.dir / "Pièces jointes"
        self.keyring = FakeKeyring()
        FakeGmail.instances.clear()
        for p in (mock.patch.object(gmail.imaplib, "IMAP4_SSL", FakeGmail),
                  mock.patch.object(reglages, "keyring", self.keyring)):
            p.start()
            self.addCleanup(p.stop)

    def save(self, password=GOOD_PASSWORD, label="0-Auto", config_path=None):
        """Bouton « Enregistrer » de l'onglet Réglages."""
        return reglages.check_settings(config_path or self.config_path, "maman@gmail.com", password,
                                     label, f'"{self.out}"')

    def download(self, essai=False, config_path=None):
        """Bouton « Télécharger » (ou « Essai ») ; renvoie les messages affichés."""
        lines = []
        telechargement.download(config_path or self.config_path, essai, lines.append)
        return "\n".join(lines)

    def files(self):
        return sorted(p.name for p in self.out.iterdir()) if self.out.exists() else []

    # ---- réglages

    def test_reglages_valides(self):
        self.save()
        self.assertEqual(reglages.read_config_file(self.config_path), {
            "adresse_gmail": "maman@gmail.com", "libelle_gmail": "0-Auto", "dossier_destination": str(self.out),
            "dossier_majeurs": "", "ordre_nom": ["date", "expediteur", "objet", "original"],
            "ignorer_images_integrees": True, "tri_parties": ["objet", "original"]})
        self.assertEqual(self.keyring.store, {(reglages.KEYRING_SERVICE, "maman@gmail.com"): GOOD_PASSWORD})
        self.assertTrue(self.out.is_dir())

    def test_mot_de_passe_refuse(self):
        with self.assertRaisesRegex(reglages.ConfigError, "Mot de passe refusé"):
            self.save(password="mauvais")
        self.assertEqual(self.keyring.store, {})  # rien de mémorisé
        self.assertFalse(self.config_path.exists())

    def test_libelle_inexistant(self):
        with self.assertRaises(reglages.LabelError) as ctx:
            self.save(label="Inexistant")
        # la boîte de réception sous son nom français, sans les dossiers système
        self.assertEqual(ctx.exception.labels, ["Boîte de réception", "0-Auto", "Reçus"])
        self.assertFalse(self.config_path.exists())

    def test_mot_de_passe_vide_garde_l_ancien(self):
        self.save()
        self.save(password="")  # champ laissé vide : on garde celui enregistré
        self.assertEqual(self.keyring.store[(reglages.KEYRING_SERVICE, "maman@gmail.com")], GOOD_PASSWORD)

    def test_reponse_de_gmail_affichee(self):
        with self.assertRaisesRegex(reglages.ConfigError, r"Réponse de Gmail : \[AUTHENTICATIONFAILED\]"):
            self.save(password="mauvais")

    def test_espaces_invisibles_retires(self):
        self.save(password="abcd\u00a0abcd abcd\tabcd")  # espaces insécables du copier-coller
        self.assertEqual(self.keyring.store[(reglages.KEYRING_SERVICE, "maman@gmail.com")], GOOD_PASSWORD)

    def test_premier_mot_de_passe_obligatoire(self):
        with self.assertRaisesRegex(reglages.ConfigError, "mot de passe d'application"):
            self.save(password="")

    def test_adresse_invalide(self):
        with self.assertRaisesRegex(reglages.ConfigError, "pas une adresse"):
            reglages.check_settings(self.config_path, "maman", GOOD_PASSWORD, "0-Auto", str(self.out))

    # ---- téléchargement

    def test_sans_reglages(self):
        with self.assertRaisesRegex(reglages.ConfigError, "Aucun réglage"):
            self.download()

    def test_essai(self):
        self.save()
        out = self.download(essai=True)
        self.assertIn("3 mail(s) avec pièce jointe dans « 0-Auto », dont 3 nouveau(x)", out)
        self.assertIn("Rien n'a été téléchargé", out)
        self.assertEqual(self.files(), [])

    def test_essai_limite_aux_mails_recents(self):
        self.save()
        with mock.patch.object(telechargement, "ESSAI_MAX", 2):
            out = self.download(essai=True)
        self.assertIn("seuls les 2 plus récents sont regardés", out)
        self.assertNotIn("Facture", out)  # le plus ancien n'est pas regardé
        self.assertIn("Devis cuisine", out)
        self.assertIn("1 autre(s) mail(s) plus ancien(s) seraient aussi traités", out)
        fetched = [c[1] for c in FakeGmail.instances[-1].commands if c[0] == "FETCH" and c[2] == "(BODY.PEEK[])"]
        self.assertEqual(fetched, [b"2", b"3"])

    def test_coupure_en_cours_journal_garde(self):
        """Connexion perdue au 3e mail : les 2 premiers sont dans le journal et ne seront pas repris."""
        self.save()
        real_fetch = gmail.fetch_message
        def fetch(imap, uid):
            if uid == b"3":
                raise OSError("connexion perdue")
            return real_fetch(imap, uid)
        with mock.patch.object(gmail, "fetch_message", fetch):
            with self.assertRaises(OSError):
                self.download()
        journal = (self.out / telechargement.JOURNAL_NAME).read_text(encoding="utf-8-sig")
        self.assertIn("scan-0012.pdf", journal)
        self.assertIn("dont 1 nouveau(x)", self.download())

    def test_classement_puis_relance(self):
        self.save()
        out = self.download()
        self.assertIn("dont 3 nouveau(x)", out)
        self.assertEqual(self.files(), [
            "2026-12-15_Plomberie-Martin_Devis-cuisine_devis.pdf",
            "2026-12-15_Plomberie-Martin_Devis-cuisine_plan.jpg",
            "2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf",
            "gmauty_journal_telechargements.csv",
            "gmauty_mails_traites.txt",  # à côté du journal, donc partagé par OneDrive
        ])
        self.assertEqual((self.out / "2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf").read_bytes(), b"%PDF-1")
        journal = (self.out / telechargement.JOURNAL_NAME).read_text(encoding="utf-8-sig")
        self.assertEqual(len(journal.strip().splitlines()), 4)  # en-tête + 3 fichiers
        self.assertEqual(len(telechargement.read_ids(self.out / telechargement.DONE_NAME)), 3)  # logo seul compris

        self.assertIn("dont 0 nouveau(x)", self.download())
        self.assertEqual(len(self.files()), 5)  # aucun doublon

    def test_liste_des_libelles(self):
        self.assertEqual(reglages.fetch_labels(self.config_path), [])  # pas encore réglé : liste vide
        self.save()
        self.assertEqual(reglages.fetch_labels(self.config_path), ["Boîte de réception", "0-Auto", "Reçus"])
        self.keyring.store.clear()  # mot de passe absent : liste vide, sans erreur
        self.assertEqual(reglages.fetch_labels(self.config_path), [])

    def test_boite_de_reception(self):
        config = self.save(label="Boîte de réception")
        self.assertEqual(config["libelle_gmail"], "INBOX")
        out = self.download()
        self.assertIn("2 mail(s) avec pièce jointe dans la boîte de réception", out)
        self.assertIn("2026-12-15_Plomberie-Martin_Avis-d-imposition_avis.pdf", self.files())

    def test_libelle_puis_boite_de_reception_sans_doublon(self):
        self.save()
        self.download()
        self.save(label="boite de reception")  # tapé à la main, sans accents
        self.assertIn("dont 1 nouveau(x)", self.download())  # la facture, déjà téléchargée, est reconnue

    def test_logo_signale_dans_le_compte_rendu(self):
        self.save()
        self.assertIn("logo.png : ignoré", self.download(essai=True))

    def test_reglages_avances(self):
        reglages.check_settings(self.config_path, "maman@gmail.com", GOOD_PASSWORD, "0-Auto", str(self.out),
                                order=["objet", "original"], skip_embedded_images=False)
        self.download()
        self.assertIn("Facture-n4521_scan-0012.pdf", self.files())
        self.assertIn("Logo-seul_logo.png", self.files())

    def test_gmail_jamais_modifie(self):
        self.save()
        self.download()
        for server in FakeGmail.instances:
            for cmd in server.commands:
                self.assertNotIn(cmd[0], {"SELECT", "STORE", "COPY", "MOVE", "EXPUNGE"}, cmd)
                if cmd[0] == "FETCH" and "BODY" in cmd[2]:
                    self.assertIn("PEEK", cmd[2])  # le mail reste non lu

    def test_identifiants_par_lots(self):
        self.save()
        FakeGmail.instances.clear()
        self.download(essai=True)
        msgid_fetches = [c for c in FakeGmail.instances[0].commands if c[0] == "FETCH" and c[2] == "(X-GM-MSGID)"]
        self.assertEqual(msgid_fetches, [("FETCH", "1,2,3", "(X-GM-MSGID)")])

    def test_mot_de_passe_supprime_chez_google(self):
        self.save()
        self.keyring.store[(reglages.KEYRING_SERVICE, "maman@gmail.com")] = "ancien-supprime"
        with self.assertRaisesRegex(reglages.ConfigError, "onglet Réglages"):
            self.download()

    def test_plusieurs_pc(self):
        """Autre PC : son propre dossier programme, même dossier de destination (OneDrive)."""
        self.save()
        self.download()  # PC du bureau
        laptop = Path(tempfile.mkdtemp()) / "config.json"
        self.save(config_path=laptop)
        self.assertIn("dont 0 nouveau(x)", self.download(config_path=laptop))
        self.assertEqual(len(self.files()), 5)  # aucun doublon

    def test_internet_coupe(self):
        self.save()
        with mock.patch.object(gmail.imaplib, "IMAP4_SSL", side_effect=OSError("getaddrinfo failed")):
            with self.assertRaisesRegex(ConnectionError, "Internet est-il coupé"):
                self.download()

    def test_fichier_gmauty_log(self):
        traces.start(self.dir)
        handler = traces.logger.handlers[-1]
        self.addCleanup(handler.close)
        self.addCleanup(traces.logger.removeHandler, handler)
        self.save()
        self.download()
        text = (self.dir / traces.LOG_NAME).read_text(encoding="utf-8")
        self.assertIn("Gmauty dev démarre", text)
        self.assertIn("Réglages enregistrés : boîte 0-Auto", text)
        self.assertIn("3 pièce(s) jointe(s) de 2 mail(s) enregistrées", text)
        self.assertNotIn("Facture", text)  # rien du contenu des mails


if __name__ == "__main__":
    unittest.main()
