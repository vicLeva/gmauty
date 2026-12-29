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
- Answer the 3 questions:
  1. *Adresse Gmail*: the Gmail address, then the app password (nothing shows while typing, that's normal);
  2. *Libellé Gmail*: the Gmail label of the messages to process;
  3. *Dossier*: the folder where attachments are saved.

> **Tip, folder path:** open the folder in File Explorer, click the address bar at the top, copy with
> **Ctrl+C**, then paste into the program with **Ctrl+V** (or right-click).

The program then shows what it would do, without downloading anything. You're set.

**4. Desktop shortcut (optional)**

Right-click **Gmauty.exe** > **Show more options** > **Send to** > **Desktop (create shortcut)**.

---

## Usage

1. In Gmail, put the label on the messages whose attachments you want.
2. Double-click **Gmauty.exe** (or its shortcut).

Files land in the chosen folder, with a `journal_pieces_jointes.csv` log listing everything.

> **Several computers?** Install Gmauty on each one and pick the same OneDrive folder: the list of
> processed messages is kept in that folder, so a message handled on one computer is skipped on the others.

> **First real run:** every message already in the label is processed. Remove the label first from
> messages whose attachments you already filed by hand, to avoid duplicates.

| File in the folder                 | What it does                                   |
|------------------------------------|------------------------------------------------|
| `Gmauty.exe`                       | files the attachments of new messages          |
| `Essai (ne telecharge rien).bat`   | dry run: shows what would be done              |
| `Modifier les reglages.bat`        | changes the address, label or folder           |

---

## Updating

When a new version is out, the program says so at launch (*Nouvelle version disponible*).
Download [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip) again and extract it into the same folder,
replacing `Gmauty.exe`. Settings, password and the list of processed messages are kept.

---

## Troubleshooting

| Message                                | What to do                                                                  |
|----------------------------------------|-----------------------------------------------------------------------------|
| *Mot de passe refusé* (password refused) | Use the app password (16 letters), not your Gmail password. If it was deleted, create a new one (step 1). |
| *Le libellé … est introuvable* (label not found) | Run `Modifier les reglages.bat`: the program lists the existing labels. |
| The antivirus blocks the program       | Allow `Gmauty.exe` in the antivirus.                                        |
| Windows blocks it with no "Run anyway" button | That's *Smart App Control*, which blocks unsigned programs. It can be turned off in *Windows Security* > *App & browser control* > *Smart App Control settings*. |
| Process all messages again             | Delete `mails_deja_traites.txt` in the destination folder.                  |

---

## Privacy

Everything stays on the computer. The program only talks to Gmail, and to GitHub to check for a new version
(GitHub learns nothing about your messages).
The app password is kept in the Windows Credential Manager, the settings in `config.json`
next to the program. To revoke access: delete the app password at <https://myaccount.google.com/apppasswords>.

---

<details>
<summary>For developers</summary>

```
pip install -r requirements.txt pyinstaller
python gmauty.py --essai                          # run from source (dry run)
python -m unittest discover -s tests -v           # offline tests
```

Release a version: `git tag v1.2.0 && git push origin v1.2.0`. GitHub Actions builds the exe
and attaches `Gmauty.zip` to the release.

Advanced settings, to add by hand to `config.json`:
`modele_nom` (default `{date}_{expediteur}_{objet}_{original}`), `longueur_max_nom`,
`ignorer_images_integrees`, `regles` (extract a field from the subject or body with a regular
expression, for example `{"champ": "ref", "motif": "facture n°\\s*(\\d+)"}`, then use `{ref}` in `modele_nom`).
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
- Répondre aux 3 questions :
  1. l'adresse Gmail, puis le mot de passe d'application (rien ne s'affiche pendant la saisie, c'est normal) ;
  2. le libellé Gmail des mails à traiter ;
  3. le dossier où enregistrer les pièces jointes.

> **Astuce, chemin du dossier :** ouvrir le dossier dans l'Explorateur, cliquer dans la barre d'adresse
> en haut, copier avec **Ctrl+C**, puis coller dans le programme avec **Ctrl+V** (ou clic droit).

Le programme montre alors ce qu'il ferait, sans rien télécharger. C'est prêt.

**4. Raccourci sur le Bureau (facultatif)**

Clic droit sur **Gmauty.exe** > **Afficher d'autres options** > **Envoyer vers** >
**Bureau (créer un raccourci)**.

### Utilisation

1. Dans Gmail, mettre le libellé sur les mails dont on veut les pièces jointes.
2. Double-cliquer sur **Gmauty.exe** (ou son raccourci).

Les fichiers arrivent dans le dossier choisi, avec un `journal_pieces_jointes.csv` qui liste tout.

> **Plusieurs ordinateurs ?** Installer Gmauty sur chacun et choisir le même dossier OneDrive : la liste des
> mails traités est gardée dans ce dossier, donc un mail traité sur un ordinateur est ignoré sur les autres.

> **Premier vrai lancement :** tous les mails déjà dans le libellé sont traités. Retirer d'abord le libellé
> des mails dont les pièces jointes ont déjà été classées à la main, pour éviter les doublons.

| Fichier du dossier                 | Rôle                                              |
|------------------------------------|---------------------------------------------------|
| `Gmauty.exe`                       | classe les pièces jointes des nouveaux mails      |
| `Essai (ne telecharge rien).bat`   | montre ce qui serait fait, sans rien télécharger  |
| `Modifier les reglages.bat`        | change l'adresse, le libellé ou le dossier        |

### Mettre à jour

Quand une nouvelle version sort, le programme le signale au lancement (*Nouvelle version disponible*).
Retélécharger [**Gmauty.zip**](../../releases/latest/download/Gmauty.zip) et l'extraire dans le même dossier,
en remplaçant `Gmauty.exe`. Les réglages, le mot de passe et la liste des mails traités sont gardés.

### En cas de problème

| Message                          | Que faire                                                                 |
|----------------------------------|---------------------------------------------------------------------------|
| *Mot de passe refusé*            | Utiliser le mot de passe d'application (16 lettres), pas celui de Gmail. S'il a été supprimé, en créer un nouveau (étape 1). |
| *Le libellé … est introuvable*   | Lancer `Modifier les reglages.bat` : le programme liste les libellés existants. |
| L'antivirus bloque le programme  | Autoriser `Gmauty.exe` dans l'antivirus.                                  |
| Windows bloque sans bouton « Exécuter quand même » | C'est le *Contrôle intelligent des applications*, qui bloque les programmes non signés. Il se désactive dans *Sécurité Windows* > *Contrôle des applications et du navigateur* > *Paramètres du contrôle intelligent des applications*. |
| Retraiter tous les mails         | Supprimer `mails_deja_traites.txt` dans le dossier de destination.        |

### Confidentialité

Tout reste sur l'ordinateur. Le programme ne parle qu'à Gmail, et à GitHub pour savoir s'il existe une nouvelle
version (GitHub n'apprend rien de vos mails).
Le mot de passe d'application est gardé dans le gestionnaire d'identifiants de Windows,
les réglages dans `config.json` à côté du programme. Pour couper l'accès :
supprimer le mot de passe d'application sur <https://myaccount.google.com/apppasswords>.

---

MIT License / Licence MIT : [LICENSE](LICENSE). Provided "as is", without warranty / Fourni « tel quel », sans garantie.
