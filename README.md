<p align="center"><img src="assets/gmauty.png" width="128" alt=""></p>

<h1 align="center">Gmauty</h1>

<p align="center">🇫🇷 <a href="#francais"><b>Version française plus bas</b></a></p>

Gmauty is a small Windows program that takes the attachments of the Gmail messages in a label
(for example **0-Auto**), saves them to a folder and renames them:

```
2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf
  date    sender            subject       original name
```

Gmail is never modified: messages stay in their label, and unread messages stay unread.
Messages already processed are skipped on later runs.

> The program itself speaks French. The few words you'll see are translated below.

---

## Installation

**1. Create a Gmail app password**

- Go to <https://myaccount.google.com/apppasswords> (signed in to the right Gmail account).
- Type a name, for example `Gmauty`, then **Create**.
- Keep the 16-letter code it shows.

> Page not found? Turn on [2-Step Verification](https://myaccount.google.com/signinoptions/twosv) first.

**2. Download the program**

- Download [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip).
- Right-click the zip > **Extract All**, to a folder **outside OneDrive**,
  for example `C:\Users\<your name>\Gmauty`.

**3. First launch**

- Double-click **Gmauty.exe**.
- If Windows shows "Windows protected your PC": **More info** > **Run anyway**.
- The *Réglages* (settings) tab opens. Fill in the Gmail address, the app password, the Gmail label
  and the arrival folder, where attachments land (**Parcourir…** to pick it), then click **Enregistrer** (save).

Gmauty checks everything with Gmail before saving. Then tick **Mode essai** (trial mode) and click
**Télécharger les pièces jointes** to see what it would do, without downloading anything. You're set.

**4. Desktop shortcut (optional)**

Right-click **Gmauty.exe** > **Show more options** > **Send to** > **Desktop (create shortcut)**.

---

## Usage

1. In Gmail, put the label on the messages whose attachments you want.
2. Open **Gmauty.exe** (or its shortcut) and click **Télécharger les pièces jointes** (download attachments).

Files land in the chosen folder, with a `gmauty_journal_telechargements.csv` log listing everything.
All the files Gmauty creates start with `gmauty`.

> **Several computers?** Install Gmauty on each one and pick the same OneDrive folder: the list of
> processed messages is kept in that folder, so a message handled on one computer is skipped on the others.

| Button                             | What it does                                   |
|------------------------------------|------------------------------------------------|
| **Télécharger les pièces jointes** | saves the attachments of new messages          |
| **Trier les fichiers**             | sorts the files of the arrival folder (below)  |
| **Mode essai**                     | trial mode: shows what would be done, without downloading or moving anything |
| **Ouvrir le dossier d'arrivée**    | opens the arrival folder                       |
| *Réglages* tab                     | changes the address, password, label or folders |

**Sorting.** In *Réglages*, pick the *Dossier des majeurs*: each subfolder named with one word in capitals
(`DUPONT`, `MARTIN-DUPONT`) is a person's folder. **Trier les fichiers** moves each file of the arrival folder
whose name contains exactly one of these names (capitals and accents don't matter; `MARTIN-DUPONT` is also
found written `Martindupont`). Other files stay where they are and are listed, to be sorted by hand.
If a name is missing, add it at the end of the file name after a `_` (`..._scan-12_DUPONT.pdf`) and sort again.
Moves are listed in `gmauty_journal_tri.csv`.

Advanced settings (*Réglages* tab): the order of the parts of file names, whether to skip logos and
signature images (small images shown in the message text; when in doubt, an image is kept), and which parts
of the name sorting looks in (untick *Expéditeur* if a sender could share a name with a person).

---

## Updating

When a new version is out, the program says so at launch (*Nouvelle version disponible*).
Download [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip) again and extract it into the same folder,
replacing `Gmauty.exe`. Settings, password and the list of processed messages are kept.
The two `.bat` files left by versions 1.3 and earlier can be deleted.
Since version 1.5, Gmauty's files start with `gmauty`. Once **every** computer is updated, the old
`mails_deja_traites.txt` in the arrival folder can be deleted (its content has been copied);
the old `journal_pieces_jointes.csv` can be kept as history.

---

## Troubleshooting

| Message                                | What to do                                                                  |
|----------------------------------------|-----------------------------------------------------------------------------|
| *Mot de passe refusé* (password refused) | Use the app password (16 letters), not your Gmail password. If it was deleted, create a new one (step 1). |
| *Le libellé … n'existe pas* (label not found) | The *Réglages* tab lists the existing labels in the *Libellé Gmail* list. |
| The antivirus blocks the program       | Allow `Gmauty.exe` in the antivirus.                                        |
| Windows blocks it with no "Run anyway" button | That's *Smart App Control*, which blocks unsigned programs. It can be turned off in *Windows Security* > *App & browser control* > *Smart App Control settings*. |
| Process all messages again             | Delete `gmauty_mails_traites.txt` in the arrival folder.                    |
| Any other problem                      | Send the `gmauty.log` file, next to the program, to whoever helps you (it contains no message subject or sender). |

---

## Privacy

Everything stays on the computer. The program only talks to Gmail, and to GitHub to check for a new version
(GitHub learns nothing about your messages).
The app password is kept in the Windows Credential Manager, the settings in `gmauty_config.json`
next to the program. To revoke access: delete the app password at <https://myaccount.google.com/apppasswords>.

---

<details>
<summary>For developers</summary>

```
pip install -r requirements.txt
python app.py                                     # run from source
python -m unittest discover -s tests -v           # offline tests
powershell -ExecutionPolicy Bypass -File build.ps1   # tests + dist\Gmauty.exe + Gmauty.zip
```

`build.ps1` is also what GitHub Actions runs, with the exact versions of `requirements-build.txt`.
Release a version: `git tag v1.4.0 && git push origin v1.4.0`. GitHub Actions builds the exe
and attaches `Gmauty.zip` to the release.

Code, in `gmauty/`:

| Module              | Role                                                         |
|---------------------|--------------------------------------------------------------|
| `fenetre.py`        | the window (tkinter); `app.py` at the root launches it       |
| `reglages.py`       | `gmauty_config.json`, password (Windows Credential Manager), *Enregistrer* button |
| `telechargement.py` | *Télécharger* button: new messages, files, journal, list of processed messages |
| `mails.py`          | reading a message: subject, sender, date, attachments, embedded images |
| `nommage.py`        | file names                                                   |
| `tri.py`            | *Trier* button: sorts files into each person's folder        |
| `gmail.py`          | everything that talks to Gmail (IMAP)                        |
| `mise_a_jour.py`    | checks GitHub for a new version                              |
| `traces.py`         | `gmauty.log` next to the program, for remote support         |

Only Gmail is supported for now. Another provider (Outlook…) would be a module next to `gmail.py`
offering the same functions; the other modules only use those.

An embedded image is skipped only if it is an image, shown in the message text (`cid:` reference)
and smaller than 50 KB: anything else is saved, so that no real attachment is lost.
</details>

<br>

---
---

<a id="francais"></a>

## Version française

Gmauty est un petit programme Windows qui récupère les pièces jointes des mails Gmail d'un libellé
(par exemple **0-Auto**), les enregistre dans un dossier et les renomme :

```
2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf
  date    expéditeur        objet         nom d'origine
```

Gmail n'est jamais modifié : les mails restent dans leur libellé, et les mails non lus restent non lus.
Les mails déjà traités sont ignorés aux lancements suivants.

### Installation

**1. Créer un mot de passe d'application Gmail**

- Aller sur <https://myaccount.google.com/apppasswords> (connecté au bon compte Gmail).
- Taper un nom, par exemple `Gmauty`, puis **Créer**.
- Garder de côté le code de 16 lettres affiché.

> La page n'existe pas ? Il faut d'abord activer la
> [validation en deux étapes](https://myaccount.google.com/signinoptions/twosv).

**2. Télécharger le programme**

- Télécharger [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip).
- Clic droit sur le zip > **Extraire tout**, vers un dossier **hors de OneDrive**,
  par exemple `C:\Users\<votre nom>\Gmauty`.

**3. Premier lancement**

- Double-cliquer sur **Gmauty.exe**.
- Si Windows affiche « Windows a protégé votre ordinateur » :
  **Informations complémentaires** > **Exécuter quand même**.
- L'onglet **Réglages** s'ouvre. Remplir l'adresse Gmail, le mot de passe d'application, le libellé Gmail
  et le dossier d'arrivée des pièces jointes (**Parcourir…** pour le choisir), puis cliquer sur **Enregistrer**.

Gmauty vérifie tout auprès de Gmail avant d'enregistrer. Cocher ensuite **Mode essai** et cliquer sur
**Télécharger les pièces jointes** pour voir ce qu'il ferait, sans rien télécharger. C'est prêt.

**4. Raccourci sur le Bureau (facultatif)**

Clic droit sur **Gmauty.exe** > **Afficher d'autres options** > **Envoyer vers** >
**Bureau (créer un raccourci)**.

### Utilisation

1. Dans Gmail, mettre le libellé sur les mails dont on veut les pièces jointes.
2. Ouvrir **Gmauty.exe** (ou son raccourci) et cliquer sur **Télécharger les pièces jointes**.

Les fichiers arrivent dans le dossier choisi, avec un `gmauty_journal_telechargements.csv` qui liste tout.
Tous les fichiers créés par Gmauty commencent par `gmauty`.

> **Plusieurs ordinateurs ?** Installer Gmauty sur chacun et choisir le même dossier OneDrive : la liste des
> mails traités est gardée dans ce dossier, donc un mail traité sur un ordinateur est ignoré sur les autres.

| Bouton                             | Rôle                                              |
|------------------------------------|---------------------------------------------------|
| **Télécharger les pièces jointes** | enregistre les pièces jointes des nouveaux mails  |
| **Trier les fichiers**             | range les fichiers du dossier d'arrivée (voir plus bas) |
| **Mode essai**                     | montre ce qui serait fait, sans rien télécharger ni déplacer |
| **Ouvrir le dossier d'arrivée**    | ouvre le dossier d'arrivée                        |
| Onglet **Réglages**                | change l'adresse, le mot de passe, le libellé ou les dossiers |

**Tri.** Dans **Réglages**, choisir le *Dossier des majeurs* : chaque sous-dossier dont le nom est un seul mot
en majuscules (`DUPONT`, `MARTIN-DUPONT`) est le dossier d'un majeur. **Trier les fichiers** déplace chaque fichier
du dossier d'arrivée dont le nom contient exactement un de ces noms (majuscules et accents sans importance ;
`MARTIN-DUPONT` est aussi trouvé écrit `Martindupont`). Les autres fichiers restent sur place et sont listés,
pour être triés à la main. S'il manque le nom, l'ajouter à la fin du nom du fichier après un `_`
(`..._scan-12_DUPONT.pdf`) et relancer le tri. Les déplacements sont notés dans `gmauty_journal_tri.csv`.

Réglages avancés (onglet **Réglages**) : l'ordre des parties du nom des fichiers, le choix d'ignorer les logos
et images de signature (petites images affichées dans le texte du mail ; dans le doute, une image est gardée),
et les parties du nom où le tri cherche (décocher *Expéditeur* si un expéditeur peut porter le nom d'un majeur).

### Mettre à jour

Quand une nouvelle version sort, le programme le signale au lancement (*Nouvelle version disponible*).
Retélécharger [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip) et l'extraire dans le même dossier,
en remplaçant `Gmauty.exe`. Les réglages, le mot de passe et la liste des mails traités sont gardés.
Les deux fichiers `.bat` des versions 1.3 et précédentes peuvent être supprimés.
Depuis la version 1.5, les fichiers de Gmauty commencent par `gmauty`. Une fois **tous** les ordinateurs à jour,
l'ancien `mails_deja_traites.txt` du dossier d'arrivée peut être supprimé (son contenu a été recopié) ;
l'ancien `journal_pieces_jointes.csv` peut être gardé comme historique.

### En cas de problème

| Message                          | Que faire                                                                 |
|----------------------------------|---------------------------------------------------------------------------|
| *Mot de passe refusé*            | Utiliser le mot de passe d'application (16 lettres), pas celui de Gmail. S'il a été supprimé, en créer un nouveau (étape 1). |
| *Le libellé … n'existe pas*      | L'onglet **Réglages** propose les libellés existants dans la liste *Libellé Gmail*. |
| L'antivirus bloque le programme  | Autoriser `Gmauty.exe` dans l'antivirus.                                  |
| Windows bloque sans bouton « Exécuter quand même » | C'est le *Contrôle intelligent des applications*, qui bloque les programmes non signés. Il se désactive dans *Sécurité Windows* > *Contrôle des applications et du navigateur* > *Paramètres du contrôle intelligent des applications*. |
| Retraiter tous les mails         | Supprimer `gmauty_mails_traites.txt` dans le dossier d'arrivée.           |
| Autre problème                   | Envoyer le fichier `gmauty.log`, à côté du programme, à la personne qui aide (il ne contient ni objet ni expéditeur de mail). |

### Confidentialité

Tout reste sur l'ordinateur. Le programme ne parle qu'à Gmail, et à GitHub pour savoir s'il existe une nouvelle
version (GitHub n'apprend rien de vos mails).
Le mot de passe d'application est gardé dans le gestionnaire d'identifiants de Windows,
les réglages dans `gmauty_config.json` à côté du programme. Pour couper l'accès :
supprimer le mot de passe d'application sur <https://myaccount.google.com/apppasswords>.

---

MIT License / Licence MIT : [LICENSE](LICENSE). Provided "as is", without warranty / Fourni « tel quel », sans garantie.
