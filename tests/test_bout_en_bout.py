"""Parcours complet contre un faux serveur Gmail : premier lancement, classement, relance.

Le faux serveur renvoie les réponses dans le format observé avec le vrai Gmail.
Lancer : python -m unittest -v
"""

import builtins
import imaplib
import io
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gmauty  # noqa: E402

GOOD_PASSWORD = "abcdabcdabcdabcd"


def raw_mail(subject, files, inline_logo=False):
    m = EmailMessage()
    m["Subject"] = subject
    m["From"] = '"Plomberie Martin" <contact@martin.fr>'
    m["Date"] = "Tue, 15 Dec 2026 10:30:00 +0100"
    m["Message-ID"] = f"<{abs(hash(subject))}@martin.fr>"
    m.set_content("Bonjour, ci-joint le document.")
    if inline_logo:
        m.add_attachment(b"\x89PNG", maintype="image", subtype="png", filename="logo.png", disposition="inline")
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
    }

    def __init__(self, host):
        self.selected = None
        self.commands = []
        FakeGmail.instances.append(self)

    def login(self, user, password):
        if password != GOOD_PASSWORD:
            raise imaplib.IMAP4.error(b"[AUTHENTICATIONFAILED] Invalid credentials (Failure)")
        return "OK", [b"authenticated"]

    def select(self, mailbox, readonly=False):
        self.commands.append(("SELECT" if not readonly else "EXAMINE", mailbox))
        name = gmauty.imap_utf7_decode(mailbox.strip('"'))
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
        patches = [
            mock.patch.object(gmauty.imaplib, "IMAP4_SSL", FakeGmail),
            mock.patch.object(gmauty, "keyring", self.keyring),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_program(self, inputs=(), passwords=(), **flags):
        args = Namespace(essai=False, configurer=False, config=str(self.config_path))
        for k, v in flags.items():
            setattr(args, k, v)
        answers, secrets = iter(inputs), iter(passwords)
        out = io.StringIO()
        def fake_input(prompt=""):
            print(prompt)  # la question apparaît dans la sortie, comme à l'écran
            return next(answers)

        with mock.patch.object(builtins, "input", fake_input), \
                mock.patch.object(gmauty.getpass, "getpass", lambda prompt="": next(secrets)), \
                redirect_stdout(out):
            code = gmauty.run(args)
        return code, out.getvalue()

    def files(self):
        return sorted(p.name for p in self.out.iterdir()) if self.out.exists() else []

    def first_launch(self):
        return self.run_program(
            inputs=["pas-une-adresse", "maman@gmail.com", "Inexistant", "0-Auto", f'"{self.out}"'],
            passwords=["mauvais", GOOD_PASSWORD],
        )

    def test_premier_lancement(self):
        code, out = self.first_launch()
        self.assertEqual(code, 0)
        self.assertIn("Ce n'est pas une adresse mail", out)
        self.assertIn("Mot de passe refusé", out)
        self.assertIn("Libellés existants : 0-Auto, Reçus", out)  # sans INBOX ni dossiers système
        self.assertEqual(gmauty.read_config_file(self.config_path), {
            "adresse_gmail": "maman@gmail.com", "libelle_gmail": "0-Auto", "dossier_destination": str(self.out)})
        # le mot de passe n'est mémorisé qu'une fois accepté
        self.assertEqual(self.keyring.store, {(gmauty.KEYRING_SERVICE, "maman@gmail.com"): GOOD_PASSWORD})
        # premier lancement = essai : rien de téléchargé, rien de mémorisé comme traité
        self.assertIn("Relancer le programme", out)
        self.assertEqual(self.files(), [])
        self.assertFalse((self.out / gmauty.DONE_NAME).exists())

    def test_classement_puis_relance(self):
        self.first_launch()
        code, out = self.run_program()  # mot de passe mémorisé : aucune question
        self.assertEqual(code, 0)
        self.assertIn("3 mail(s) avec pièce jointe dans « 0-Auto », dont 3 nouveau(x)", out)
        self.assertEqual(self.files(), [
            "2026-12-15_Plomberie-Martin_Devis-cuisine_devis.pdf",
            "2026-12-15_Plomberie-Martin_Devis-cuisine_plan.jpg",
            "2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf",
            "journal_pieces_jointes.csv",
            "mails_deja_traites.txt",  # à côté du journal, donc partagé par OneDrive
        ])
        self.assertEqual(len(gmauty.read_ids(self.out / gmauty.DONE_NAME)), 3)  # logo seul compris
        self.assertEqual((self.out / "2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf").read_bytes(), b"%PDF-1")
        journal = (self.out / "journal_pieces_jointes.csv").read_text(encoding="utf-8-sig")
        self.assertEqual(len(journal.strip().splitlines()), 4)  # en-tête + 3 fichiers

        code, out = self.run_program()
        self.assertIn("dont 0 nouveau(x)", out)
        self.assertEqual(len(self.files()), 5)  # aucun doublon

    def test_gmail_jamais_modifie(self):
        self.first_launch()
        self.run_program()
        for server in FakeGmail.instances:
            for cmd in server.commands:
                self.assertNotIn(cmd[0], {"SELECT", "STORE", "COPY", "MOVE", "EXPUNGE"}, cmd)
            for cmd in server.commands:
                if cmd[0] == "FETCH" and "BODY" in cmd[2]:
                    self.assertIn("PEEK", cmd[2])  # le mail reste non lu

    def test_identifiants_par_lots(self):
        self.first_launch()
        FakeGmail.instances.clear()
        self.run_program(essai=True)
        msgid_fetches = [c for c in FakeGmail.instances[0].commands if c[0] == "FETCH" and c[2] == "(X-GM-MSGID)"]
        self.assertEqual(msgid_fetches, [("FETCH", "1,2,3", "(X-GM-MSGID)")])

    def test_mot_de_passe_memorise_refuse(self):
        self.first_launch()
        self.keyring.store[(gmauty.KEYRING_SERVICE, "maman@gmail.com")] = "ancien-supprime"
        code, out = self.run_program(passwords=[GOOD_PASSWORD], essai=True)
        self.assertEqual(code, 0)
        self.assertIn("Le mot de passe mémorisé est refusé", out)
        self.assertEqual(self.keyring.store[(gmauty.KEYRING_SERVICE, "maman@gmail.com")], GOOD_PASSWORD)

    def test_modifier_les_reglages(self):
        self.first_launch()
        # Entrée partout : garde les valeurs actuelles
        code, out = self.run_program(inputs=["", "", ""], configurer=True)
        self.assertEqual(code, 0)
        self.assertIn("1/3  Adresse Gmail [maman@gmail.com]", out)  # valeurs actuelles proposées
        self.assertIn(f"3/3  Dossier où enregistrer les pièces jointes [{self.out}]", out)
        self.assertEqual(gmauty.read_config_file(self.config_path)["libelle_gmail"], "0-Auto")

    def second_pc(self):
        """Autre PC : son propre dossier programme, même dossier de destination (OneDrive)."""
        other = Path(tempfile.mkdtemp())
        gmauty.save_config(other / "config.json", dict(
            gmauty.ADVANCED_DEFAULTS, adresse_gmail="maman@gmail.com", libelle_gmail="0-Auto",
            dossier_destination=str(self.out)))
        return other / "config.json"

    def test_plusieurs_pc(self):
        self.first_launch()
        self.run_program()  # PC du bureau : classe les 3 mails
        code, out = self.run_program(config=str(self.second_pc()))  # portable
        self.assertEqual(code, 0)
        self.assertIn("dont 0 nouveau(x)", out)
        self.assertEqual(len(self.files()), 5)  # aucun doublon

    def test_reprise_liste_v1_2(self):
        """Jusqu'à la v1.2, la liste était à côté du programme : elle est reprise, rien n'est retéléchargé."""
        self.first_launch()
        old_list = self.dir / gmauty.DONE_NAME
        old_list.write_text("gm:1001\ngm:1002\ngm:1003\n", encoding="utf-8")
        code, out = self.run_program(essai=True)
        self.assertIn("dont 0 nouveau(x)", out)
        self.assertTrue(old_list.exists())  # l'essai ne déplace rien
        code, out = self.run_program()
        self.assertIn("dont 0 nouveau(x)", out)
        self.assertFalse(old_list.exists())
        self.assertEqual(gmauty.read_ids(self.out / gmauty.DONE_NAME), {"gm:1001", "gm:1002", "gm:1003"})
        self.assertEqual(self.files(), ["mails_deja_traites.txt"])

    def test_reglages_abimes(self):
        self.config_path.write_text('{"adresse_gmail": "maman@gmail.com"', encoding="utf-8")
        code, out = self.run_program(inputs=["maman@gmail.com", "0-Auto", str(self.out)], passwords=[GOOD_PASSWORD])
        self.assertEqual(code, 0)
        self.assertIn("mal écrit", out)
        self.assertEqual(gmauty.load_config(self.config_path)["libelle_gmail"], "0-Auto")


if __name__ == "__main__":
    unittest.main()
