<p align="center"><img src="assets/gmauty.png" width="128" alt=""></p>

<h1 align="center">Gmauty</h1>

<p align="center">🇫🇷 <a href="#francais"><b>Version française plus bas</b></a></p>

Gmauty is a small Windows program for the attachments of your Gmail messages:

1. **Download**: it saves the attachments of the messages in a Gmail label (for example **0-Auto**)
   to a folder, and gives them a clear name:
   `2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf` (date, sender, subject, original name).
2. **Sort**: it moves each file into the folder of the person it is about (`DUPONT`, `MARTIN`…).

Gmail is never modified, and each message is downloaded only once.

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
- The *Réglages* (settings) tab opens. Fill it in, then click **Enregistrer** (save):
  - your Gmail address, the app password and the Gmail label
    (**0-Auto** by default; once set up, the list shows all your labels, and *Boîte de réception* for the whole inbox);
  - the *Dossier d'arrivée* (arrival folder), where attachments are saved;
  - the *Dossier des majeurs*, the folder that holds one folder per person, named in capitals (`DUPONT`).
    Only folders named with capital letters and dashes count (`DUPONT`, `MARTIN-DUPONT`):
    a space, a digit or a lowercase letter leaves the folder out (`Archives`, `DUPONT JEAN`, `DUPONT2`).

**4. Desktop shortcut (optional)**

Right-click **Gmauty.exe** > **Show more options** > **Send to** > **Desktop (create shortcut)**.

---

## Usage

1. In Gmail, put the label on the messages whose attachments you want.
2. In Gmauty, click **Télécharger les pièces jointes** (download attachments).
3. Click **Trier les fichiers** (sort files): each file whose name contains a person's name goes into
   that person's folder.

Files that can't be sorted (no name found, or several) stay in the arrival folder and are listed.
Add the person's name at the end of the file name, after a `_` (`..._scan-0012_DUPONT.pdf`), and sort again.

> **Tip:** tick **Mode essai** (trial mode) to see what would be done, without downloading or moving anything (for downloads, it looks at the 100 most recent new mails).

> **Several computers?** Install Gmauty on each one and choose the same OneDrive folders:
> a message downloaded on one computer is not downloaded again on the others.

The *Réglages avancés* (advanced settings) let you change the order of the parts of the file names,
skip logos and signature images, and choose where sorting looks for names.

---

## Updating

When a new version is out, Gmauty says so at launch (*Nouvelle version disponible*): click the message,
download **Gmauty.zip** and extract it into the same folder, replacing `Gmauty.exe`. Your settings are kept.

---

## Troubleshooting

| Message or problem                     | What to do                                                                  |
|----------------------------------------|-----------------------------------------------------------------------------|
| *Mot de passe refusé* (password refused) | Use the app password (16 letters), not your Gmail password. If it was deleted, create a new one (step 1). |
| *Le libellé … n'existe pas* (label not found) | Pick the label from the *Libellé Gmail* list in *Réglages*.           |
| The antivirus blocks the program       | Allow `Gmauty.exe` in the antivirus.                                        |
| Windows blocks it with no "Run anyway" button | That's *Smart App Control*. It can be turned off in *Windows Security* > *App & browser control* > *Smart App Control settings*. |
| Something else                         | Send the `gmauty.log` file, next to Gmauty.exe, to whoever helps you.       |

---

## Privacy

Everything stays on your computer: Gmauty only talks to Gmail, and to GitHub to check for updates.
To cut its access to Gmail, delete the app password at <https://myaccount.google.com/apppasswords>.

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
Release a version: `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub Actions builds the exe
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

Files Gmauty creates all start with `gmauty`: `gmauty_config.json` and `gmauty.log` next to the exe;
`gmauty_mails_traites.txt` (processed messages, shared through OneDrive),
`gmauty_journal_telechargements.csv` and `gmauty_journal_tri.csv` in the arrival folder.
The password is kept in the Windows Credential Manager, never in a file.

File names: the parts are separated by `_` and always present (an empty part becomes `sans-objet`, etc.),
each limited to 40 characters, so that sorting can find each part by its position.

Sorting: a person is a subfolder of the *Dossier des majeurs* whose name is only capital letters (accents allowed) and dashes between them.
A name matches as a whole word, ignoring case and accents; `MARTIN-DUPONT` also matches `Martindupont`.
Only the ticked parts of a Gmauty name are searched, plus anything added after them;
a file not named by Gmauty is searched in full. A file matching zero or several persons is never moved.
</details>

<br>

---
---

<a id="francais"></a>

## Version française

Gmauty est un petit programme Windows pour les pièces jointes de vos mails Gmail :

1. **Télécharger** : il enregistre les pièces jointes des mails d'un libellé Gmail (par exemple **0-Auto**)
   dans un dossier, et leur donne un nom clair :
   `2026-12-15_Plomberie-Martin_Facture-n4521_scan-0012.pdf` (date, expéditeur, objet, nom d'origine).
2. **Trier** : il range chaque fichier dans le dossier du majeur concerné (`DUPONT`, `MARTIN`…).

Gmail n'est jamais modifié, et chaque mail n'est téléchargé qu'une fois.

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
- L'onglet **Réglages** s'ouvre. Le remplir, puis cliquer sur **Enregistrer** :
  - l'adresse Gmail, le mot de passe d'application et le libellé Gmail
    (**0-Auto** par défaut ; une fois réglé, la liste propose tous vos libellés, et *Boîte de réception* pour toute la boîte) ;
  - le *Dossier d'arrivée*, où sont enregistrées les pièces jointes ;
  - le *Dossier des majeurs*, qui contient un dossier par majeur, nommé en majuscules (`DUPONT`).
    Seuls comptent les dossiers nommés avec des lettres majuscules et des tirets (`DUPONT`, `MARTIN-DUPONT`) :
    un espace, un chiffre ou une minuscule écarte le dossier (`Archives`, `DUPONT JEAN`, `DUPONT2`).

**4. Raccourci sur le Bureau (facultatif)**

Clic droit sur **Gmauty.exe** > **Afficher d'autres options** > **Envoyer vers** >
**Bureau (créer un raccourci)**.

### Utilisation

1. Dans Gmail, mettre le libellé sur les mails dont on veut les pièces jointes.
2. Dans Gmauty, cliquer sur **Télécharger les pièces jointes**.
3. Cliquer sur **Trier les fichiers** : chaque fichier dont le nom contient le nom d'un majeur va dans
   son dossier.

Les fichiers qui n'ont pas pu être triés (aucun nom trouvé, ou plusieurs) restent dans le dossier d'arrivée
et sont listés. Ajouter le nom du majeur à la fin du nom du fichier, après un `_` (`..._scan-0012_DUPONT.pdf`),
puis relancer le tri.

> **Astuce :** cocher **Mode essai** pour voir ce qui serait fait, sans rien télécharger ni déplacer (pour le téléchargement, il regarde les 100 nouveaux mails les plus récents).

> **Plusieurs ordinateurs ?** Installer Gmauty sur chacun et choisir les mêmes dossiers OneDrive :
> un mail téléchargé sur un ordinateur n'est pas retéléchargé sur les autres.

Les **Réglages avancés** permettent de changer l'ordre des parties du nom des fichiers, d'ignorer les logos
et images de signature, et de choisir où le tri cherche les noms.

### Mettre à jour

Quand une nouvelle version sort, Gmauty le signale au lancement (*Nouvelle version disponible*) : cliquer sur
le message, télécharger **Gmauty.zip** et l'extraire dans le même dossier, en remplaçant `Gmauty.exe`.
Les réglages sont gardés.

### En cas de problème

| Message ou problème              | Que faire                                                                 |
|----------------------------------|---------------------------------------------------------------------------|
| *Mot de passe refusé*            | Utiliser le mot de passe d'application (16 lettres), pas celui de Gmail. S'il a été supprimé, en créer un nouveau (étape 1). |
| *Le libellé … n'existe pas*      | Choisir le libellé dans la liste *Libellé Gmail* de l'onglet **Réglages**. |
| L'antivirus bloque le programme  | Autoriser `Gmauty.exe` dans l'antivirus.                                  |
| Windows bloque sans bouton « Exécuter quand même » | C'est le *Contrôle intelligent des applications*. Il se désactive dans *Sécurité Windows* > *Contrôle des applications et du navigateur* > *Paramètres du contrôle intelligent des applications*. |
| Autre chose                      | Envoyer le fichier `gmauty.log`, à côté de Gmauty.exe, à la personne qui aide. |

### Confidentialité

Tout reste sur l'ordinateur : Gmauty ne parle qu'à Gmail, et à GitHub pour savoir s'il existe une nouvelle version.
Pour lui retirer l'accès à Gmail, supprimer le mot de passe d'application sur <https://myaccount.google.com/apppasswords>.

---

MIT License / Licence MIT : [LICENSE](LICENSE). Provided "as is", without warranty / Fourni « tel quel », sans garantie.
